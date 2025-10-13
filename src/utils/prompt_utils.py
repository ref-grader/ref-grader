"""
Prompt Utilities

Functions for loading and formatting prompts for LLM interactions.
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional


def load_prompt(filepath: str) -> str:
    """
    Load prompt from MD file.
    
    Args:
        filepath: Path to the prompt file
        
    Returns:
        Prompt content as string
        
    Raises:
        FileNotFoundError: If prompt file doesn't exist
        IOError: If file cannot be read
    """
    prompt_path = Path(filepath)
    
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt file not found: {filepath}")
    
    try:
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read()
    except IOError as e:
        raise IOError(f"Error reading prompt file {filepath}: {e}")


def append_data_to_prompt(prompt: str, **kwargs) -> str:
    """
    Append data to the end of a prompt in a structured format.
    
    Args:
        prompt: Base prompt text
        **kwargs: Data to append, including:
            - problem: Problem statement
            - student_solution: Student's solution
            - expert_solutions: List of expert solutions
            - model_solution: Model/reference solution
            - rubric: Grading rubric
            - representatives: Stage 1 representatives
            - similar_solution: Similar expert solution
            
    Returns:
        Formatted prompt with data appended
    """
    data_section = "\n\n--- INPUT DATA ---\n"
    
    if 'problem' in kwargs:
        data_section += f"\n[Problem Statement]:\n{kwargs['problem']}\n"
    
    if 'student_solution' in kwargs:
        data_section += f"\n[Given Student Solution]:\n{kwargs['student_solution']}\n"
    
    if 'expert_solutions' in kwargs:
        data_section += f"\n[Raw AoPS Posts]:\n"
        for i, sol in enumerate(kwargs['expert_solutions'], 1):
            data_section += f"\n--- Post {i} ---\n{sol}\n"
    
    if 'model_solution' in kwargs:
        data_section += f"\n[Correct Model Solution]:\n{kwargs['model_solution']}\n"
    
    if 'rubric' in kwargs:
        data_section += f"\n[Detailed Rubric (out of 7 points)]:\n{kwargs['rubric']}\n"
    
    if 'representatives' in kwargs:
        data_section += f"\n[Expert Solution Representatives]:\n{json.dumps(kwargs['representatives'], indent=2)}\n"
    
    if 'similar_solution' in kwargs:
        data_section += f"\n[Similar Expert Solution]:\n{kwargs['similar_solution']}\n"
    
    return prompt + data_section


def format_stage2_prompt(prompt: str, problem: str, representatives: List[Dict], student_solution: str) -> str:
    """
    Format prompt for stage 2 (similarity assessment) with specific data structure.
    
    Args:
        prompt: Base prompt text
        problem: Problem statement
        representatives: List of representative solutions
        student_solution: Student's solution
        
    Returns:
        Formatted prompt
    """
    data_section = "\n\n--- INPUT DATA ---\n"
    data_section += f"\n[Problem Statement]:\n{problem}\n"
    data_section += f"\n[Expert Solution Representatives]:\n{json.dumps(representatives, indent=2)}\n"
    data_section += f"\n[Student Solution]:\n{student_solution}\n"
    
    return prompt + data_section


def format_3stage_prompt(prompt: str, problem: str, student_solution: str, similar_solution: str) -> str:
    """
    Format prompt for 3-stage workflow grading.
    
    Args:
        prompt: Base prompt text  
        problem: Problem statement
        student_solution: Student's solution
        similar_solution: Similar expert solution for comparison
        
    Returns:
        Formatted prompt
    """
    data_section = "\n\n--- INPUT DATA ---\n"
    data_section += f"\n[Problem Statement]:\n{problem}\n"
    data_section += f"\n[Contestant's proposed solution]:\n{student_solution}\n"
    data_section += f"\n[Reference correct solution]:\n{similar_solution}\n"
    
    return prompt + data_section


def validate_prompt_placeholders(prompt: str, required_sections: List[str]) -> bool:
    """
    Validate that a prompt contains required sections or placeholders.
    
    Args:
        prompt: Prompt text to validate
        required_sections: List of required section names
        
    Returns:
        True if all required sections are found
    """
    for section in required_sections:
        if f"[{section}]" not in prompt and f"{{{section}}}" not in prompt:
            return False
    return True


def format_json_to_markdown(json_data: Any, indent_level: int = 0) -> str:
    """
    Recursively format a JSON object into a human-readable markdown string.

    Args:
        json_data: The JSON data (dict, list, or primitive) to format.
        indent_level: The current level of indentation for lists.

    Returns:
        A formatted markdown string.
    """
    indent = "  " * indent_level
    if isinstance(json_data, dict):
        markdown_str = ""
        for key, value in json_data.items():
            # Format key nicely and handle None or empty values
            formatted_key = key.replace("_", " ").title()
            if value is None or (isinstance(value, (list, dict)) and not value):
                markdown_str += f"{indent}- **{formatted_key}:** N/A\n"
            else:
                markdown_str += f"{indent}- **{formatted_key}:**\n{format_json_to_markdown(value, indent_level + 1)}"
        return markdown_str
    elif isinstance(json_data, list):
        markdown_str = ""
        for item in json_data:
            markdown_str += f"{format_json_to_markdown(item, indent_level)}"
        return markdown_str
    else:
        # Handle primitive types
        return f"{indent}- {str(json_data)}\n"


def get_prompt_path(prompt_key: str, context: Dict[str, Any] = None) -> str:
    """
    Get the appropriate prompt file path based on a key and dynamic context.
    
    Args:
        prompt_key: The key for the prompt (e.g., 'analysis', 'rubric', 'grading_with_error_analysis').
        context: An optional dictionary containing dynamic values for path formatting.

    Returns:
        Path to the prompt file.
    """
    if context is None:
        context = {}

    base_path = "prompts/"
    
    # This map now contains the definitive path templates.
    prompt_map = {
        "clustering": "similarity_assesment/solution_clustering.MD",
        "similarity": "similarity_assesment/similarity_assesment.MD",
        "analysis": "solution_analysis/{analysis_type}.MD",
        "rubric": "rubrics_design/{rubric_type}.MD",
        "relative_grading": "graders/relative_grader.MD",
        "relative_grading_organized": "graders/relative_grader_organized.MD",
        "strict_grading": "graders/strict_grader.MD",
        "explicit_error_analysis_grading": "graders/relative_grader_with_explicit_error_analysis.MD",
        "absolute_grading": "graders/absolute_grader.MD",
        "3stage_grading": "graders/relative_grader_without_rubrics.MD",
        "error_analysis_with_score": "error_analysis_and_explanation/error_explanation_with_score.MD",
        "error_analysis_inferred_label": "error_analysis_and_explanation/error_explanation_inferred_label.MD",
        "error_analysis_with_label": "error_analysis_and_explanation/error_explanation_with_label.MD",
        "error_propagation_analysis": "error_analysis_and_explanation/error_propagation_analysis.MD",
        "grading_with_error_analysis": "graders/relative_grader_with_error_analysis_input.MD",
    }
    
    path_template = prompt_map.get(prompt_key)
    
    if not path_template:
        raise ValueError(f"Unknown prompt key: {prompt_key}")
        
    # Dynamically format the path if placeholders are present
    if "{" in path_template and "}" in path_template:
        # Extract required keys from the template (e.g., 'analysis_type')
        required_keys = [part.split('}')[0] for part in path_template.split('{') if '}' in part]
        
        format_values = {}
        for key in required_keys:
            if key in context:
                # Ensure we are using the .value of enums if they are passed
                enum_or_val = context[key]
                format_values[key] = enum_or_val.value if hasattr(enum_or_val, 'value') else enum_or_val
            else:
                raise ValueError(f"Missing required context key '{key}' for prompt path '{prompt_key}'")
        
        final_path = path_template.format(**format_values)
    else:
        final_path = path_template
        
    return f"{base_path}{final_path}"


def format_error_analysis_prompt(
    base_prompt: str,
    problem: str,
    tagged_solution: str,
    final_comments: str = "",
    correctness_label: Optional[str] = None
) -> str:
    """
    Format error analysis prompt with problem, tagged solution, and comments.
    
    Args:
        base_prompt: The base prompt template
        problem: Problem statement
        tagged_solution: Solution with error tags
        final_comments: Optional final comments about the solution
        correctness_label: Optional correctness label (for with_label variant)
        
    Returns:
        Formatted prompt for error analysis
    """
    # Handle empty final comments as specified by user
    # Convert to string and handle various data types (float, NaN, etc.)
    if final_comments is not None:
        comments_str = str(final_comments).strip()
        # Check if it's a meaningful value (not NaN, empty, or 'nan')
        if not comments_str or comments_str.lower() in ['nan', 'none', '']:
            final_comments = "There is no comment for this solution"
        else:
            final_comments = comments_str
    else:
        final_comments = "There is no comment for this solution"
    
    # Build the prompt with required components
    formatted_prompt = base_prompt + "\n\n"
    formatted_prompt += f"**Problem Statement**:\n{problem}\n\n"
    formatted_prompt += f"**Tagged Solution**:\n{tagged_solution}\n\n"
    formatted_prompt += f"**Final Comments**:\n{final_comments}\n\n"

    
    # Add correctness label if provided (for with_label variant)
    if correctness_label is not None:
        # Convert to string and handle various data types (float, NaN, etc.)
        label_str = str(correctness_label).strip()
        
        # Check if it's a meaningful value (not NaN, empty, or 'nan')
        if label_str and label_str.lower() not in ['nan', 'none', '']:
            formatted_prompt += f"**Correctness Label**:\n{label_str}\n\n"
    
    return formatted_prompt 