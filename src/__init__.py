"""
Agentic Grader: Automated Math Olympiad Solution Grading System

A modular, extensible system for grading mathematical solutions using
Large Language Models with comprehensive caching and error analysis.
"""

__version__ = "1.0.0"
__author__ = "Agentic Grader Team"

# Core components
from .core.grader import MathOlympiadGrader
from .core.data_loader import DataLoaderService
from .data_structures.problem import ProblemData
from .data_structures.grading import GradingResult
from .data_structures.enums import SolutionAnalysisType, RubricDesignType
from .storage.cache_manager import PysonDBManager

# Main entry point
from .main import main

__all__ = [
    "MathOlympiadGrader",
    "DataLoaderService", 
    "ProblemData",
    "GradingResult",
    "SolutionAnalysisType",
    "RubricDesignType",
    "PysonDBManager",
    "main"
] 