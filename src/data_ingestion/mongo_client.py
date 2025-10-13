"""
MongoDB Data Fetcher

Handles MongoDB connections and data fetching for problem data.
"""

import os
from typing import Dict, Any, Optional, List
import logging

logger = logging.getLogger(__name__)


class MongoDataFetcher:
    """Handles MongoDB connections and data fetching."""
    
    def __init__(self):
        """Initialize the MongoDB data fetcher."""
        self.collection = None
        self.mongo_available = False
        
        try:
            from pymongo import MongoClient
            self.mongo_available = True
            self._initialize_connection()
        except ImportError:
            logger.warning("pymongo not available. MongoDB functionality will be disabled.")
    
    def _initialize_connection(self):
        """Initialize MongoDB connection."""
        try:
            mongo_url = os.getenv("MONGO_URL")
            if not mongo_url:
                logger.warning("MONGO_URL environment variable not set. MongoDB functionality will be disabled.")
                return
            
            from pymongo import MongoClient
            client = MongoClient(mongo_url)
            self.collection = client["AoPS"]["AoPS"]
            logger.info("MongoDB connection established successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize MongoDB connection: {e}")
            self.collection = None
    
    def is_available(self) -> bool:
        """Check if MongoDB is available and connected."""
        return self.mongo_available and self.collection is not None
    
    def fetch_problem_data(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Fetch problem data from MongoDB using URL.
        
        Args:
            url: The post URL to search for
            
        Returns:
            MongoDB document or None if not found
            
        Raises:
            Exception: If MongoDB is not available
        """
        if not self.is_available():
            raise Exception("MongoDB connection not available")
        
        query = {
            "post_url": url,
            "is_duplicate": False
        }
        
        try:
            documents = list(self.collection.find(query))
            
            if documents:
                if len(documents) > 1:
                    logger.warning(f"Multiple documents found for URL: {url}, using first one")
                return documents[0]
            else:
                logger.warning(f"No document found for URL: {url}")
                return None
                
        except Exception as e:
            logger.error(f"Error fetching data for URL {url}: {e}")
            return None
    
    def fetch_multiple_problems(self, urls: List[str]) -> Dict[str, Optional[Dict[str, Any]]]:
        """
        Fetch problem data for multiple URLs.
        
        Args:
            urls: List of URLs to fetch data for
            
        Returns:
            Dictionary mapping URLs to their MongoDB documents (or None if not found)
        """
        if not self.is_available():
            raise Exception("MongoDB connection not available")
        
        results = {}
        
        for url in urls:
            results[url] = self.fetch_problem_data(url)
        
        return results
    
    def get_connection_info(self) -> Dict[str, Any]:
        """
        Get information about the MongoDB connection.
        
        Returns:
            Dictionary with connection information
        """
        return {
            'mongo_available': self.mongo_available,
            'connection_active': self.is_available(),
            'mongo_url_set': bool(os.getenv("MONGO_URL")),
            'collection_name': 'AoPS.AoPS' if self.is_available() else None
        }
    
    def test_connection(self) -> bool:
        """
        Test the MongoDB connection.
        
        Returns:
            True if connection is working, False otherwise
        """
        if not self.is_available():
            return False
        
        try:
            # Try to perform a simple query
            self.collection.find_one({}, {"_id": 1})
            return True
        except Exception as e:
            logger.error(f"MongoDB connection test failed: {e}")
            return False 