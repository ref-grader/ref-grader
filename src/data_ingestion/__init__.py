"""
Data Ingestion Package

This package provides functionality for ingesting annotated data from various sources,
including Excel files with MongoDB integration, with comprehensive validation
and batch processing capabilities.
"""

from .excel_mongo_loader import ExcelMongoDataLoader
from .excel_processor import ExcelProcessor
from .mongo_client import MongoDataFetcher
from .statistics import StatisticsCalculator

__all__ = [
    'ExcelMongoDataLoader',
    'ExcelProcessor', 
    'MongoDataFetcher',
    'StatisticsCalculator'
] 