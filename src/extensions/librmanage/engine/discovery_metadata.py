"""Safe metadata, file-identification, catalog, and acquisition primitives."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from typing import Annotated, Any, Dict, List, Literal, Optional, Union
from urllib.parse import urljoin, urlparse

import requests
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, field_validator
from bs4 import BeautifulSoup
from soupsieve import SelectorSyntaxError, compile as compile_css_selector


EXTENSION_ROLES = frozenset({
    "metadata_source",
    "web_scraper",
    "file_download",
    "acquisition",
})
METADATA_FIELDS = frozenset({"title", "author", "description", "cover", "language", "identifier"})
MetadataField = Literal["title", "author", "description", "cover", "language", "identifier"]
MAX_QUERY_LENGTH = 160
MAX_OPDS_BYTES = 1_000_000
MAX_OPDS_ENTRIES = 500
METADATA_RULE_SCHEMA_VERSION = 1
LNREADER_ADAPTER_SCHEMA_VERSION = 1


class MetadataSourceError(RuntimeError):
    """A metadata source failed or returned an invalid response."""


class _MetadataSelectorObjectV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selector: str = Field(min_length=1, max_length=256)

    @field_validator("selector")
    @classmethod
    def validate_selector(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("CSS selector cannot be empty.")
        try:
            compile_css_selector(value)
        except SelectorSyntaxError as exc:
            raise ValueError("Selector is not valid CSS.") from exc
        return value


class WebToEpubMetadataRuleV1(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: Literal[1] = Field(alias="schemaVersion")
    id: str = Field(min_length=1, max_length=96, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")
    host: str = Field(
        min_length=1,
        max_length=253,
        pattern=r"^(?:[A-Za-z0-9-]+\.)*[A-Za-z0-9-]+$",
    )
    metadata_selectors: Dict[
        MetadataField,
        Union[str, _MetadataSelectorObjectV1],
    ] = Field(alias="metadataSelectors", min_length=1)

    @field_validator("host")
    @classmethod
    def normalize_host(cls, value: str) -> str:
        return value.lower()

    @field_validator("metadata_selectors")
    @classmethod
    def validate_selectors(cls, selectors):
        for value in selectors.values():
            selector = value.selector if isinstance(value, _MetadataSelectorObjectV1) else value
            if not selector.strip() or len(selector) > 256:
                raise ValueError("CSS selectors must be non-empty and at most 256 characters.")
            try:
                compile_css_selector(selector.strip())
            except SelectorSyntaxError as exc:
                raise ValueError("Selector is not valid CSS.") from exc
        return selectors


class _LNReaderAdapterCommonV1(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: Literal[1] = Field(alias="schemaVersion")
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    name: str = Field(min_length=1, max_length=120, pattern=r".*\S.*")
    permitted_hosts: List[
        Annotated[str, Field(min_length=1, max_length=253, pattern=r"^(?:[A-Za-z0-9-]+\.)*[A-Za-z0-9-]+$")]
    ] = Field(alias="permittedHosts", min_length=1, json_schema_extra={"uniqueItems": True})
    supported_fields: List[MetadataField] = Field(
        alias="supportedFields",
        min_length=1,
        json_schema_extra={"uniqueItems": True},
    )

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Adapter name cannot be empty.")
        return value

    @field_validator("permitted_hosts")
    @classmethod
    def normalize_hosts(cls, hosts: List[str]) -> List[str]:
        normalized = []
        for host in hosts:
            host = host.lower()
            if not re.fullmatch(r"(?:[a-z0-9-]+\.)*[a-z0-9-]+", host):
                raise ValueError("Each permitted host must be a hostname without a scheme or path.")
            normalized.append(host)
        if len(normalized) != len(set(normalized)):
            raise ValueError("permittedHosts must not contain duplicates.")
        return normalized

    @field_validator("supported_fields")
    @classmethod
    def reject_duplicate_fields(cls, fields: List[str]) -> List[str]:
        if len(fields) != len(set(fields)):
            raise ValueError("supportedFields must not contain duplicates.")
        return fields


class LNReaderMetadataSourceAdapterV1(_LNReaderAdapterCommonV1):
    role: Literal["metadata_source"]
    capabilities: List[Literal["metadata_lookup"]] = Field(min_length=1, max_length=1)


class LNReaderWebScraperAdapterV1(_LNReaderAdapterCommonV1):
    role: Literal["web_scraper"]
    capabilities: List[Literal["metadata_only"]] = Field(min_length=1, max_length=1)


LNReaderMetadataAdapterV1 = Annotated[
    Union[LNReaderMetadataSourceAdapterV1, LNReaderWebScraperAdapterV1],
    Field(discriminator="role"),
]

WEBTOEPUB_METADATA_RULE_V1_SCHEMA = WebToEpubMetadataRuleV1.model_json_schema(by_alias=True)
LNREADER_METADATA_ADAPTER_V1_SCHEMA = TypeAdapter(LNReaderMetadataAdapterV1).json_schema(by_alias=True)


def _validation_message(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors()
    )


def normalize_lnreader_metadata_adapter(adapter: Dict[str, Any]) -> Dict[str, Any]:
    """Validate a versioned, metadata-only LNReader adapter manifest."""
    try:
        normalized = TypeAdapter(LNReaderMetadataAdapterV1).validate_python(adapter)
    except ValidationError as exc:
        raise ValueError(f"Invalid LNReader metadata adapter v1: {_validation_message(exc)}") from exc
    return normalized.model_dump()


def normalize_extension_manifest(manifest: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ValueError("Extension manifest must be an object.")

    extension_id = manifest.get("id")
    role = manifest.get("role")
    if not isinstance(extension_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", extension_id):
        raise ValueError("Extension id must use lowercase letters, digits, underscores, or hyphens.")
    if role not in EXTENSION_ROLES:
        raise ValueError("Extension role is not supported.")

    normalized = {
        "id": extension_id,
        "name": str(manifest.get("name") or extension_id)[:120],
        "role": role,
        "version": str(manifest.get("version") or "1.0.0")[:32],
        "permitted_hosts": [],
        "capabilities": [],
    }

    hosts = manifest.get("permitted_hosts", [])
    if not isinstance(hosts, list):
        raise ValueError("permitted_hosts must be a list.")
    for host in hosts:
        if not isinstance(host, str) or not re.fullmatch(r"(?:[a-z0-9-]+\.)*[a-z0-9-]+", host.lower()):
            raise ValueError("Each permitted host must be a hostname without a scheme or path.")
        normalized["permitted_hosts"].append(host.lower())

    capabilities = manifest.get("capabilities", [])
    if not isinstance(capabilities, list) or any(not isinstance(item, str) for item in capabilities):
        raise ValueError("capabilities must be a list of strings.")
    normalized["capabilities"] = sorted(set(capabilities))

    if manifest.get("executable") or manifest.get("script"):
        raise ValueError("Executable extension code is not supported.")
    return normalized


def identify_file(filename: str, prefix: bytes, size_bytes: int, reported_mime: str = "") -> Dict[str, Any]:
    """Identify a file from its name and a small header sample, never its full contents."""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    evidence: List[str] = []
    detected_type = "application/octet-stream"
    status = "unknown"

    if prefix.startswith(b"%PDF-"):
        detected_type = "application/pdf"
        evidence.append("PDF signature")
        status = "identified" if extension in {".pdf", ""} else "extension_mismatch"
    elif prefix.startswith(b"PK\x03\x04"):
        evidence.append("ZIP container signature")
        if extension == ".epub" and b"application/epub+zip" in prefix[:256]:
            detected_type = "application/epub+zip"
            evidence.append("EPUB mimetype entry in file header")
            status = "identified"
        else:
            detected_type = "application/zip"
            status = "extension_mismatch" if extension == ".epub" else "identified"
    elif extension in {".txt", ".md", ".markdown"}:
        if b"\x00" not in prefix:
            try:
                prefix.decode("utf-8-sig")
                detected_type = "text/markdown" if extension in {".md", ".markdown"} else "text/plain"
                evidence.append("UTF-8 text sample and filename extension")
                status = "identified"
            except UnicodeDecodeError:
                status = "extension_mismatch"
                evidence.append("Text extension with non-UTF-8 sample")
        else:
            status = "extension_mismatch"
            evidence.append("Text extension with binary NUL byte")
    elif reported_mime and reported_mime.startswith("text/") and b"\x00" not in prefix:
        detected_type = reported_mime
        evidence.append("Browser-reported text media type")
        status = "ambiguous"
    else:
        evidence.append("No supported signature or text format detected")

    if size_bytes < 0:
        raise ValueError("size_bytes cannot be negative.")
    return {
        "file_name": name,
        "extension": extension,
        "media_type": detected_type,
        "size_bytes": size_bytes,
        "status": status,
        "evidence": evidence,
    }


def normalize_webtoepub_metadata_rules(rule_data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a declarative metadata-only rule subset; never execute parser scripts."""
    if not isinstance(rule_data, dict):
        raise ValueError("Rule data must be a JSON object.")

    supported_input_fields = {
        "schemaVersion",
        "schema_version",
        "id",
        "sourceId",
        "host",
        "urlPattern",
        "metadataSelectors",
        "metadata",
        "metadata_selectors",
        "role",
        "content_extraction",
    }
    unsupported_fields = set(rule_data) - supported_input_fields
    if unsupported_fields:
        names = ", ".join(sorted(str(field) for field in unsupported_fields))
        raise ValueError(f"Unsupported rule fields: {names}.")

    if "schemaVersion" in rule_data and "schema_version" in rule_data:
        raise ValueError("Specify only one rule schema version field.")
    schema_version = rule_data.get("schemaVersion", rule_data.get("schema_version", METADATA_RULE_SCHEMA_VERSION))
    if (
        isinstance(schema_version, bool)
        or not isinstance(schema_version, int)
        or schema_version != METADATA_RULE_SCHEMA_VERSION
    ):
        raise ValueError(f"Rule schema version {METADATA_RULE_SCHEMA_VERSION} is required.")
    if "role" in rule_data and rule_data["role"] != "web_scraper":
        raise ValueError("Metadata rules must declare the web_scraper role.")
    if "content_extraction" in rule_data and rule_data["content_extraction"] is not False:
        raise ValueError("Content extraction is unsupported by metadata rule schema v1.")
    if "host" in rule_data and "urlPattern" in rule_data:
        raise ValueError("Specify only one source host field.")
    if "id" in rule_data and "sourceId" in rule_data:
        raise ValueError("Specify only one rule id field.")

    source_id = rule_data.get("id") or rule_data.get("sourceId") or "imported-webtoepub-rule"
    if not isinstance(source_id, str) or len(source_id) > 96:
        raise ValueError("Rule source id must be a short string.")
    raw_host = rule_data.get("host") or rule_data.get("urlPattern")
    if not isinstance(raw_host, str):
        raise ValueError("A declared source host is required.")
    parsed_host = urlparse(raw_host if "://" in raw_host else f"https://{raw_host}")
    if parsed_host.username or parsed_host.password:
        raise ValueError("Rule source host cannot contain credentials.")
    host = parsed_host.hostname
    if not host or not re.fullmatch(r"(?:[a-z0-9-]+\.)*[a-z0-9-]+", host.lower()):
        raise ValueError("Rule host must be a valid hostname.")

    selector_keys = ("metadataSelectors", "metadata", "metadata_selectors")
    supplied_selector_keys = [key for key in selector_keys if key in rule_data]
    if len(supplied_selector_keys) > 1:
        raise ValueError("Specify only one metadata selector object.")
    raw_selectors = rule_data[supplied_selector_keys[0]] if supplied_selector_keys else {}
    if not isinstance(raw_selectors, dict):
        raise ValueError("Metadata selectors must be an object.")

    unsupported_metadata_fields = set(raw_selectors) - METADATA_FIELDS
    if unsupported_metadata_fields:
        names = ", ".join(sorted(str(field) for field in unsupported_metadata_fields))
        raise ValueError(f"Unsupported metadata selector fields: {names}.")

    try:
        validated = WebToEpubMetadataRuleV1.model_validate({
            "schemaVersion": schema_version,
            "id": source_id,
            "host": host.lower(),
            "metadataSelectors": raw_selectors,
        })
    except ValidationError as exc:
        raise ValueError(f"Invalid WebToEpub metadata rule v1: {_validation_message(exc)}") from exc

    selectors: Dict[str, str] = {}
    for field, value in validated.metadata_selectors.items():
        if isinstance(value, dict):
            value = value["selector"]
        elif isinstance(value, _MetadataSelectorObjectV1):
            value = value.selector
        selectors[field] = value.strip()
    return {
        "schema_version": METADATA_RULE_SCHEMA_VERSION,
        "id": validated.id,
        "role": "web_scraper",
        "host": validated.host,
        "metadata_selectors": selectors,
        "content_extraction": False,
    }


def extract_webtoepub_metadata(html: str, page_url: str, rule_data: Dict[str, Any]) -> Dict[str, Any]:
    """Apply supported CSS selectors to one permitted page; never extract chapters."""
    if not isinstance(html, str) or len(html.encode("utf-8")) > 2_000_000:
        raise ValueError("Page HTML must be a string no larger than 2 MB.")
    parsed_page = urlparse(page_url)
    if parsed_page.scheme != "https" or not parsed_page.hostname:
        raise ValueError("Metadata pages must use HTTPS.")

    rules = normalize_webtoepub_metadata_rules(rule_data)
    host = parsed_page.hostname.lower()
    permitted_host = rules["host"]
    if host != permitted_host and not host.endswith("." + permitted_host):
        raise ValueError("Page host does not match the declared metadata source host.")

    soup = BeautifulSoup(html, "html.parser")
    metadata: Dict[str, Any] = {}
    for field, selector in rules["metadata_selectors"].items():
        element = soup.select_one(selector)
        if element is None:
            continue
        if field == "cover":
            value = element.get("content") or element.get("src") or element.get("href")
            if not isinstance(value, str):
                continue
            cover_url = urlparse(urljoin(page_url, value))
            if cover_url.scheme != "https" or not cover_url.hostname:
                continue
            metadata[field] = cover_url.geturl()
        else:
            value = element.get("content") if element.name == "meta" else element.get_text(" ", strip=True)
            if isinstance(value, str) and value.strip():
                metadata[field] = value.strip()[:4000 if field == "description" else 500]

    return {
        "id": rules["id"],
        "metadata": metadata,
        "source": page_url,
        "status": "candidate",
        "source_id": rules["id"],
    }


def parse_opds_catalog(xml_text: str) -> List[Dict[str, Any]]:
    """Parse OPDS/Atom catalog metadata and separate acquisition URLs from facts."""
    if not isinstance(xml_text, str) or not xml_text.strip():
        raise ValueError("OPDS feed content is required.")
    if len(xml_text.encode("utf-8")) > MAX_OPDS_BYTES:
        raise ValueError("OPDS feed exceeds the 1 MB import limit.")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", xml_text, flags=re.IGNORECASE):
        raise ValueError("OPDS feed declarations are not supported.")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError("OPDS feed is not valid XML.") from exc

    def local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    def child_text(element: ET.Element, wanted: str) -> Optional[str]:
        for child in element.iter():
            if local_name(child.tag) == wanted and child.text and child.text.strip():
                return child.text.strip()
        return None

    entries: List[Dict[str, Any]] = []
    for entry in (node for node in root.iter() if local_name(node.tag) == "entry"):
        if len(entries) >= MAX_OPDS_ENTRIES:
            break
        title = child_text(entry, "title")
        if not title:
            continue
        author = None
        for node in entry.iter():
            if local_name(node.tag) == "author":
                author = child_text(node, "name")
                if author:
                    break

        source_id = child_text(entry, "id")
        alternate_url = None
        acquisition_urls: List[str] = []
        for link in (node for node in entry.iter() if local_name(node.tag) == "link"):
            href = link.attrib.get("href", "")
            relation = link.attrib.get("rel", "").lower()
            parsed = urlparse(href)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                continue
            if relation == "alternate" and alternate_url is None:
                alternate_url = href
            elif "acquisition" in relation:
                acquisition_urls.append(href)

        metadata = {"title": title}
        if author:
            metadata["author"] = author
        identifier = child_text(entry, "identifier")
        if identifier:
            metadata["identifier"] = identifier
        description = child_text(entry, "summary") or child_text(entry, "content")
        if description:
            metadata["description"] = description[:4000]

        entries.append({
            "id": source_id or alternate_url or title,
            "metadata": metadata,
            "source": alternate_url,
            "status": "candidate",
            "acquisition_urls": acquisition_urls,
        })
    return entries


def resolve_acquisition_handoff(manifest: Dict[str, Any], platform: str) -> Dict[str, Any]:
    normalized = normalize_extension_manifest(manifest)
    if normalized["role"] != "acquisition":
        raise ValueError("Only acquisition extensions can create a handoff.")

    targets = manifest.get("targets", {})
    if not isinstance(targets, dict):
        raise ValueError("Acquisition targets must be an object.")
    target = targets.get(platform, {})
    if not isinstance(target, dict):
        target = {}

    allowed_schemes = {"https"}
    declared_schemes = manifest.get("allowed_uri_schemes", [])
    if not isinstance(declared_schemes, list):
        raise ValueError("allowed_uri_schemes must be a list.")
    for scheme in declared_schemes:
        if isinstance(scheme, str) and re.fullmatch(r"[a-z][a-z0-9+.-]*", scheme.lower()):
            allowed_schemes.add(scheme.lower())

    uri = target.get("uri")
    if uri:
        parsed = urlparse(uri)
        if parsed.scheme.lower() not in allowed_schemes:
            raise ValueError("Acquisition URI scheme is not declared by this extension.")
        if parsed.scheme.lower() == "https" and (not parsed.hostname or parsed.username or parsed.password):
            raise ValueError("Acquisition URL must be a credential-free HTTPS URL.")
        if parsed.scheme.lower() != "https" and not parsed.netloc:
            raise ValueError("Native acquisition URI must include a destination.")
        return {
            "platform": platform,
            "uri": uri,
            "label": str(target.get("label") or "Open destination")[:120],
            "outcome": "ready",
        }

    fallback = manifest.get("web_fallback")
    if fallback:
        parsed = urlparse(fallback)
        if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Acquisition fallback must be a credential-free HTTPS URL.")
        return {
            "platform": platform,
            "uri": fallback,
            "label": "Open store website",
            "outcome": "web_fallback",
        }
    return {"platform": platform, "uri": None, "label": None, "outcome": "unavailable"}


class MetadataSourcePlugin(ABC):
    @abstractmethod
    def search(self, title: str = "", author: str = "", limit: int = 10) -> List[Dict[str, Any]]:
        raise NotImplementedError


class OpenLibraryMetadataSource(MetadataSourcePlugin):
    """Fixed-host metadata lookup; this source never downloads book content."""

    endpoint = "https://openlibrary.org/search.json"

    def search(self, title: str = "", author: str = "", limit: int = 10) -> List[Dict[str, Any]]:
        if not isinstance(title, str) or not isinstance(author, str):
            raise ValueError("Title and author search terms must be strings.")
        title = title.strip()
        author = author.strip()
        if not title and not author:
            raise ValueError("Provide a title or author to search.")
        if len(title) > MAX_QUERY_LENGTH or len(author) > MAX_QUERY_LENGTH:
            raise ValueError("Search terms must be 160 characters or fewer.")
        try:
            bounded_limit = max(1, min(int(limit), 10))
        except (TypeError, ValueError) as exc:
            raise ValueError("Result limit must be a number.") from exc
        params: Dict[str, Any] = {"limit": bounded_limit}
        if title:
            params["title"] = title
        if author:
            params["author"] = author

        try:
            response = requests.get(self.endpoint, params=params, timeout=5, allow_redirects=False)
            if response.status_code != 200:
                raise MetadataSourceError(f"Open Library returned HTTP {response.status_code}.")
            payload = response.json()
        except MetadataSourceError:
            raise
        except (requests.RequestException, ValueError) as exc:
            raise MetadataSourceError(f"Open Library lookup failed: {exc}") from exc

        docs = payload.get("docs", []) if isinstance(payload, dict) else []
        candidates: List[Dict[str, Any]] = []
        for item in docs[: params["limit"]]:
            key = item.get("key")
            if not isinstance(key, str) or not re.fullmatch(r"/works/OL[0-9]+W", key):
                continue
            metadata: Dict[str, Any] = {}
            if isinstance(item.get("title"), str):
                metadata["title"] = item["title"]
            authors = item.get("author_name")
            if isinstance(authors, list) and authors and isinstance(authors[0], str):
                metadata["author"] = authors[0]
            year = item.get("first_publish_year")
            if isinstance(year, int):
                metadata["first_publish_year"] = year
            editions = item.get("edition_count")
            if isinstance(editions, int):
                metadata["edition_count"] = editions
            if not metadata:
                continue
            candidates.append({
                "id": key.removeprefix("/works/"),
                "metadata": metadata,
                "source": f"https://openlibrary.org{key}",
                "status": "candidate",
                "source_id": "openlibrary",
            })
        return candidates


class WebScraperPlugin(ABC):
    @abstractmethod
    def extract_metadata(self, html: str, page_url: str, rules: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


class DeclarativeMetadataScraper(WebScraperPlugin):
    def extract_metadata(self, html: str, page_url: str, rules: Dict[str, Any]) -> Dict[str, Any]:
        return extract_webtoepub_metadata(html, page_url, rules)


class FileDownloadPlugin(ABC):
    @abstractmethod
    def resolve_download(self, candidate: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


class AcquisitionHandoffPlugin(ABC):
    @abstractmethod
    def create_handoff(self, manifest: Dict[str, Any], platform: str) -> Dict[str, Any]:
        raise NotImplementedError


class DeviceAwareAcquisitionHandoff(AcquisitionHandoffPlugin):
    def create_handoff(self, manifest: Dict[str, Any], platform: str) -> Dict[str, Any]:
        return resolve_acquisition_handoff(manifest, platform)
