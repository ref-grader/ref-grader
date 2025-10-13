"""
Caching Utilities

Functions for generating cache keys and managing stage caching.
"""

from typing import Dict, Any, Optional, List
from ..data_structures.enums import SolutionAnalysisType, RubricDesignType, GraderType, ReferenceSelectionType, ErrorAnalysisType


def generate_unified_stage_key(stage_name: str, **kwargs) -> str:
    """
    Generate unified stage key that handles all workflow types and configurations.
    
    Args:
        stage_name: Base stage name (e.g., "stage1", "stage2", "stage5", "stage3_grade", "absolute_grade", "error_analysis")
        **kwargs: Additional parameters that affect caching:
            - remove_tags: bool (for stages that process student solutions)
            - solution_analysis_type: SolutionAnalysisType (for stage3, stage4)
            - rubric_design_type: RubricDesignType (for stage4, stage5)
            - grader_type: GraderType (for stage5 - only adds suffix if STRICT)
            - reference_selection: ReferenceSelectionType (for stage3_grade - only adds suffix if RANDOM)
            - analysis_type: ErrorAnalysisType (for error_analysis workflow)
            - workflow: str (for distinguishing between different grading workflows)
            - model_name: str (included in stage data, not in key)
    
    Returns:
        Unified stage key for caching
    """
    # Stages that don't involve student solutions and don't have configuration variants
    if stage_name in ["stage1"]:
        return stage_name
    
    # Stage 2 always uses untagged version for similarity assessment
    elif stage_name == "stage2":
        return stage_name
    
    # Stage 3 (solution analysis) - depends on analysis type but not on tags
    elif stage_name == "stage3":
        analysis_type = kwargs.get("solution_analysis_type", SolutionAnalysisType.PLAIN)
        return f"{stage_name}_{analysis_type.value}"
    
    # Stage 4 (rubric design) - depends on both analysis and rubric types but not on tags
    elif stage_name == "stage4":
        analysis_type = kwargs.get("solution_analysis_type", SolutionAnalysisType.PLAIN)
        rubric_type = kwargs.get("rubric_design_type", RubricDesignType.PLAIN)
        return f"{stage_name}_{analysis_type.value}_{rubric_type.value}"
    
    # Stage 5 (main workflow grading) - depends on rubric type, tag processing, and grader type
    elif stage_name == "stage5":
        rubric_type = kwargs.get("rubric_design_type", RubricDesignType.PLAIN)
        remove_tags = kwargs.get("remove_tags", False)
        grader_type = kwargs.get("grader_type", GraderType.FLEXIBLE)
        
        tag_suffix = "_no_tags" if remove_tags else "_with_tags"
        
        # Only add grader suffix for non-FLEXIBLE types to maintain backward compatibility
        # FLEXIBLE (default) keeps existing key format
        if grader_type == GraderType.STRICT:
            grader_suffix = "_strict"
        elif grader_type == GraderType.EXPLICIT_ERROR_ANALYSIS:
            grader_suffix = "_explicit_error"
        elif grader_type == GraderType.FLEXIBLE_ORGANIZED:
            grader_suffix = "_organized"
        else:
            grader_suffix = ""
        
        return f"{stage_name}_{rubric_type.value}{tag_suffix}{grader_suffix}"
    
    # Stage 3 grading (3-stage workflow) - depends on tag processing and reference selection
    elif stage_name == "stage3_grade":
        remove_tags = kwargs.get("remove_tags", False)
        reference_selection = kwargs.get("reference_selection", ReferenceSelectionType.MOST_SIMILAR)
        
        tag_suffix = "_no_tags" if remove_tags else "_with_tags"
        
        # Only add reference suffix for RANDOM to maintain backward compatibility
        # MOST_SIMILAR (default) keeps existing key format
        if reference_selection == ReferenceSelectionType.RANDOM:
            ref_suffix = "_random"
        else:
            ref_suffix = ""
        
        return f"{stage_name}{tag_suffix}{ref_suffix}"
    
    # Absolute grading (1-stage workflow) - depends on tag processing
    elif stage_name == "absolute_grade":
        remove_tags = kwargs.get("remove_tags", False)
        tag_suffix = "_no_tags" if remove_tags else "_with_tags"
        return f"{stage_name}{tag_suffix}"
    
    # Error analysis workflow - depends on analysis type
    elif stage_name == "error_analysis":
        analysis_type = kwargs.get("analysis_type", ErrorAnalysisType.WITH_SCORE)
        return f"{stage_name}_{analysis_type.value}"
    
    # Stage 5 error analysis (6-stage workflow) - depends only on tag processing
    elif stage_name == "stage5_error_analysis":
        remove_tags = kwargs.get("remove_tags", False)
        tag_suffix = "_no_tags" if remove_tags else "_with_tags"
        return f"{stage_name}{tag_suffix}"
    
    # Stage 6 grading with error analysis (6-stage workflow) - depends on solution analysis type, rubric type and tag processing
    elif stage_name == "stage6_grading_with_analysis":
        analysis_type = kwargs.get("solution_analysis_type", SolutionAnalysisType.PLAIN)
        rubric_type = kwargs.get("rubric_design_type", RubricDesignType.PLAIN)
        remove_tags = kwargs.get("remove_tags", False)
        tag_suffix = "_no_tags" if remove_tags else "_with_tags"
        return f"{stage_name}_{analysis_type.value}_{rubric_type.value}{tag_suffix}"
    
    # Fallback for any unknown stages
    else:
        return stage_name


def generate_cache_key(inputs: dict) -> str:
    """
    Generate a consistent cache key from input parameters.
    
    Args:
        inputs: Dictionary of input parameters
        
    Returns:
        Cache key string
    """
    import json
    import hashlib
    
    # Create a consistent string representation
    inputs_str = json.dumps(inputs, sort_keys=True)
    
    # Generate hash
    return hashlib.md5(inputs_str.encode()).hexdigest()


def validate_cache_consistency(stage_key: str, stored_inputs: dict, current_inputs: dict) -> bool:
    """
    Validate that cached inputs match current inputs.
    
    Args:
        stage_key: The stage key for debugging
        stored_inputs: Previously cached inputs
        current_inputs: Current execution inputs
        
    Returns:
        True if inputs match, False otherwise
    """
    stored_hash = generate_cache_key(stored_inputs)
    current_hash = generate_cache_key(current_inputs)
    
    is_valid = stored_hash == current_hash
    
    if not is_valid:
        print(f"Cache miss for {stage_key}: input mismatch")
        print(f"  Stored hash: {stored_hash}")
        print(f"  Current hash: {current_hash}")
    
    return is_valid 