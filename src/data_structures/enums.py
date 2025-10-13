"""
Enumerations and Constants

Contains all enum classes and constant values used throughout the grading system.
"""

from enum import Enum


class SolutionAnalysisType(Enum):
    """Types of solution analysis for stage 3."""
    APPROACHABILITY = "approachability_based"
    PLAIN = "plain"
    
    
class RubricDesignType(Enum):
    """Types of rubric design for stage 4."""
    APPROACHABILITY = "approachability_based"
    DIFFICULTY = "difficulty_based"
    MILESTONE_APPROACHABILITY_HYBRID = "milestone_approachability_hybrid"
    MILESTONE_BASED = "milestone_based"
    PLAIN = "plain"


class GraderType(Enum):
    """Types of grader for stage 5."""
    FLEXIBLE = "FLEXIBLE"  # Uses relative_grader.MD (current behavior)
    FLEXIBLE_ORGANIZED = "FLEXIBLE_ORGANIZED"  # Uses relative_grader_organized.MD (better organized)
    STRICT = "STRICT"      # Uses strict_grader.MD (new strict behavior)
    EXPLICIT_ERROR_ANALYSIS = "EXPLICIT_ERROR_ANALYSIS"  # Uses relative_grader_with_explicit_error_analysis.MD


class ReferenceSelectionType(Enum):
    """Types of reference solution selection for 3-stage workflow."""
    MOST_SIMILAR = "MOST_SIMILAR"  # Use most similar solution (current behavior)
    RANDOM = "RANDOM"              # Use random solution from representatives


class ErrorAnalysisType(Enum):
    """Types of error analysis workflow."""
    WITH_SCORE = "with_score"              # Infer numerical score (0-7)
    INFERRED_LABEL = "inferred_label"      # Infer correctness label
    WITH_LABEL = "with_label"              # Verify given correctness label


# Stage names for caching
STAGE_NAMES = {
    "CLUSTERING": "stage1",
    "SIMILARITY": "stage2", 
    "ANALYSIS": "stage3",
    "RUBRIC": "stage4",
    "GRADING": "stage5",
    "THREE_STAGE_GRADING": "stage3_grade",
    "ABSOLUTE_GRADING": "absolute_grade",
    "ERROR_ANALYSIS": "error_analysis"
}

# Workflow types
WORKFLOW_TYPES = {
    "MAIN_5_STAGE": "main_5_stage",
    "THREE_STAGE": "3_stage", 
    "ABSOLUTE_1_STAGE": "absolute_1_stage",
    "ERROR_ANALYSIS": "error_analysis",
    "MAIN_6_STAGE": "main_6_stage"
}

# Score range
MIN_SCORE = 0
MAX_SCORE = 7

# Default configuration values
DEFAULT_MODEL = "gpt-4"
DEFAULT_CACHE_ENABLED = True
DEFAULT_REMOVE_TAGS = False 