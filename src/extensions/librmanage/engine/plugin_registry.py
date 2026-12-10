"""
plugin_registry.py — Calibre-Style Sub-Plugin Harness for Kittlibr librmanage
Models extension lifecycle hooks after calibre.customize:
  - MetadataReaderPlugin
  - MetadataWriterPlugin
  - CatalogTransformPlugin
  - AcquisitionPlugin (librget)
  - ScraperPlugin (librscrape)
Enables librget, librscrape, librfind, and libr_ai to plug directly into the ingest & catalog pipeline.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from pathlib import Path

if __package__:
    from .discovery_metadata import (
        AcquisitionHandoffPlugin,
        FileDownloadPlugin,
        MetadataSourcePlugin,
        WebScraperPlugin,
        normalize_extension_manifest,
    )
else:
    from discovery_metadata import (
        AcquisitionHandoffPlugin,
        FileDownloadPlugin,
        MetadataSourcePlugin,
        WebScraperPlugin,
        normalize_extension_manifest,
    )


class MetadataReaderPlugin(ABC):
    @abstractmethod
    def read_metadata(self, file_path: str) -> Dict[str, Any]:
        pass


class MetadataWriterPlugin(ABC):
    @abstractmethod
    def write_metadata(self, file_path: str, metadata: Dict[str, Any]) -> bool:
        pass


class CatalogTransformPlugin(ABC):
    @abstractmethod
    def transform_catalog(self, catalog: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        pass


class AcquisitionPlugin(ABC):
    """Slot for librget (OpenlibExtended / shadow libraries search and download)"""
    @abstractmethod
    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def enqueue_download(self, item_id: str, target_dir: str) -> Dict[str, Any]:
        pass


class ScraperPlugin(ABC):
    """Slot for librscrape (Web serials / WebToEpub / lncrawl EPUB 3 packager)"""
    @abstractmethod
    def scrape_and_package(self, novel_url: str, target_dir: str, chapter_limit: Optional[int] = None) -> Dict[str, Any]:
        pass


class SubPluginRegistry:
    def __init__(self):
        self.readers: List[MetadataReaderPlugin] = []
        self.writers: List[MetadataWriterPlugin] = []
        self.transformers: List[CatalogTransformPlugin] = []
        self.acquisition_plugins: Dict[str, AcquisitionPlugin] = {}
        self.scraper_plugins: Dict[str, ScraperPlugin] = {}
        self.metadata_sources: Dict[str, MetadataSourcePlugin] = {}
        self.web_scrapers: Dict[str, WebScraperPlugin] = {}
        self.file_download_plugins: Dict[str, FileDownloadPlugin] = {}
        self.acquisition_handoffs: Dict[str, AcquisitionHandoffPlugin] = {}

    def register_reader(self, plugin: MetadataReaderPlugin):
        self.readers.append(plugin)

    def register_writer(self, plugin: MetadataWriterPlugin):
        self.writers.append(plugin)

    def register_transformer(self, plugin: CatalogTransformPlugin):
        self.transformers.append(plugin)

    def register_acquisition_plugin(self, name: str, plugin: AcquisitionPlugin):
        self.acquisition_plugins[name] = plugin

    def register_scraper_plugin(self, name: str, plugin: ScraperPlugin):
        self.scraper_plugins[name] = plugin

    def register_metadata_source(self, manifest: Dict[str, Any], plugin: MetadataSourcePlugin):
        normalized = normalize_extension_manifest(manifest)
        if normalized["role"] != "metadata_source":
            raise ValueError("Metadata source plugins must declare the metadata_source role.")
        self.metadata_sources[normalized["id"]] = plugin

    def register_web_scraper(self, manifest: Dict[str, Any], plugin: WebScraperPlugin):
        normalized = normalize_extension_manifest(manifest)
        if normalized["role"] != "web_scraper":
            raise ValueError("Web scraper plugins must declare the web_scraper role.")
        self.web_scrapers[normalized["id"]] = plugin

    def register_file_download(self, manifest: Dict[str, Any], plugin: FileDownloadPlugin):
        normalized = normalize_extension_manifest(manifest)
        if normalized["role"] != "file_download":
            raise ValueError("File download plugins must declare the file_download role.")
        self.file_download_plugins[normalized["id"]] = plugin

    def register_acquisition_handoff(self, manifest: Dict[str, Any], plugin: AcquisitionHandoffPlugin):
        normalized = normalize_extension_manifest(manifest)
        if normalized["role"] != "acquisition":
            raise ValueError("Acquisition handoff plugins must declare the acquisition role.")
        self.acquisition_handoffs[normalized["id"]] = plugin


# Global registry singleton
REGISTRY = SubPluginRegistry()
