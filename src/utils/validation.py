"""
Validation Utilities

Functions for validating problem data, configurations, and workflow parameters.
"""

from typing import Dict, Any, List, Tuple
from ..data_structures.problem import ProblemData
from ..data_structures.enums import SolutionAnalysisType, RubricDesignType
from .tag_processing import validate_error_tags


def validate_problem_data(problem: ProblemData, enable_tag_validation: bool = True) -> Tuple[bool, List[str]]:
    """
    Validate problem data for completeness and correctness.
    
    Args:
        problem: Problem data to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Basic field validation - check required fields manually
    # (The dataclass __post_init__ already ran when the object was created)
    if not problem.problem_id:
        errors.append("Problem ID cannot be empty")
    if not problem.problem_statement:
        errors.append("Problem statement cannot be empty")
    if not problem.expert_solutions:
        errors.append("Expert solutions list cannot be empty")
    
    # Validate expert solutions are non-empty
    if problem.expert_solutions:
        for i, solution in enumerate(problem.expert_solutions):
            if not solution.strip():
                errors.append(f"Expert solution {i+1} is empty")
    
    # Validate error tags in student solution (if enabled)
    if enable_tag_validation:
        tags_valid, tag_errors = validate_error_tags(problem.student_solution, validate_tags=enable_tag_validation)
        if not tags_valid:
            errors.extend([f"Student solution tag error: {err}" for err in tag_errors])
    
    # Check for minimum content length
    if len(problem.problem_statement.strip()) < 10:
        errors.append("Problem statement is too short")
    
    if len(problem.student_solution.strip()) < 10:
        errors.append("Student solution is too short")
    
    return len(errors) == 0, errors


def validate_grading_config(config: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    Validate grading configuration parameters.
    
    Args:
        config: Configuration dictionary to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Check required fields
    required_fields = ['workflow']
    for field in required_fields:
        if field not in config:
            errors.append(f"Missing required field: {field}")
    
    if not errors:  # Only check workflow-specific validation if basic fields are present
        workflow = config['workflow']
        
        # Validate workflow type
        valid_workflows = ['main_5_stage', 'main_6_stage', '3_stage', 'absolute_1_stage', 'error_analysis']
        if workflow not in valid_workflows:
            errors.append(f"Invalid workflow type: {workflow}. Must be one of {valid_workflows}")
        
        # Validate 5-stage workflow configuration
        if workflow in ['main_5_stage', 'main_6_stage']:
            if 'solution_analysis' in config:
                try:
                    SolutionAnalysisType[config['solution_analysis']]
                except KeyError:
                    errors.append(f"Invalid solution_analysis type: {config['solution_analysis']}")
            
            if 'rubric_design' in config:
                try:
                    RubricDesignType[config['rubric_design']]
                except KeyError:
                    errors.append(f"Invalid rubric_design type: {config['rubric_design']}")
            
            # Validate compatibility
            if 'solution_analysis' in config and 'rubric_design' in config:
                analysis = config['solution_analysis']
                rubric = config['rubric_design']
                
                if rubric == 'APPROACHABILITY' and analysis != 'APPROACHABILITY':
                    errors.append("Approachability-based rubric requires approachability-based analysis")
                elif rubric == 'MILESTONE_APPROACHABILITY_HYBRID' and analysis != 'APPROACHABILITY':
                    errors.append("Milestone-approachability-hybrid rubric requires approachability-based analysis")
                elif rubric in ['PLAIN', 'DIFFICULTY', 'MILESTONE_BASED'] and analysis != 'PLAIN':
                    errors.append("Plain/Difficulty/Milestone-based rubric requires plain analysis")
    
    return len(errors) == 0, errors


def validate_model_config(model_name: str, api_config: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    Validate model and API configuration.
    
    Args:
        model_name: Name of the model
        api_config: API configuration dictionary
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Validate model name
    supported_models = ['gpt-4', 'gpt-3.5-turbo', 'gemini-2.5-flash', 'gemini-2.5-pro']
    if not any(supported in model_name for supported in supported_models):
        errors.append(f"Unsupported model: {model_name}")
    
    # Validate API config based on model type
    if "gpt" in model_name:
        # OpenAI-specific validation
        valid_openai_params = [
            'max_tokens', 'temperature', 'top_p', 
            'frequency_penalty', 'presence_penalty'
        ]
        for param in api_config:
            if param not in valid_openai_params:
                errors.append(f"Invalid OpenAI parameter: {param}")
        
        # Range validation
        if 'temperature' in api_config:
            temp = api_config['temperature']
            if not 0 <= temp <= 2:
                errors.append("OpenAI temperature must be between 0 and 2")
        
        if 'top_p' in api_config:
            top_p = api_config['top_p']
            if not 0 <= top_p <= 1:
                errors.append("OpenAI top_p must be between 0 and 1")
    
    elif "gemini" in model_name:
        # Gemini-specific validation
        valid_gemini_params = [
            'temperature', 'top_p', 'top_k', 'max_output_tokens',
            'thinking_budget', 'structured_output'
        ]
        for param in api_config:
            if param not in valid_gemini_params:
                errors.append(f"Invalid Gemini parameter: {param}")
        
        # Range validation
        if 'temperature' in api_config:
            temp = api_config['temperature']
            if not 0 <= temp <= 1:
                errors.append("Gemini temperature must be between 0 and 1")
        
        if 'thinking_budget' in api_config:
            budget = api_config['thinking_budget']
            if budget < -1:
                errors.append("Thinking budget must be non-negative or -1")
    
    return len(errors) == 0, errors


def validate_batch_config(problems: List[ProblemData], workflow_configs: List[Dict[str, Any]], enable_tag_validation: bool = True) -> Tuple[bool, List[str]]:
    """
    Validate batch processing configuration.
    
    Args:
        problems: List of problems to process
        workflow_configs: List of workflow configurations
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Validate problems
    if not problems:
        errors.append("No problems provided for batch processing")
    
    problem_ids = set()
    for i, problem in enumerate(problems):
        # Check for duplicate IDs
        if problem.problem_id in problem_ids:
            errors.append(f"Duplicate problem ID: {problem.problem_id}")
        problem_ids.add(problem.problem_id)
        
        # Validate individual problems
        is_valid, problem_errors = validate_problem_data(problem, enable_tag_validation)
        if not is_valid:
            errors.extend([f"Problem {i+1} ({problem.problem_id}): {err}" for err in problem_errors])
    
    # Validate workflow configurations
    if not workflow_configs:
        errors.append("No workflow configurations provided")
    
    for i, config in enumerate(workflow_configs):
        is_valid, config_errors = validate_grading_config(config)
        if not is_valid:
            errors.extend([f"Workflow config {i+1}: {err}" for err in config_errors])
    
    return len(errors) == 0, errors


def validate_file_paths(paths: Dict[str, str]) -> Tuple[bool, List[str]]:
    """
    Validate that required file paths exist and are accessible.
    
    Args:
        paths: Dictionary of path types to file paths
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    import os
    
    errors = []
    
    for path_type, path in paths.items():
        if not os.path.exists(path):
            errors.append(f"{path_type} path does not exist: {path}")
        elif not os.access(path, os.R_OK):
            errors.append(f"{path_type} path is not readable: {path}")
    
    return len(errors) == 0, errors 