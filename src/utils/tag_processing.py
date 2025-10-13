"""
Tag Processing Utilities

Functions for handling error tags in student solutions,
including validation and removal capabilities.
"""

import re
import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)


def validate_and_process_tags(solution: str, url: str, remove_tags: bool = False, validate_tags: bool = True) -> Tuple[str, bool]:
    """
    Validate error tags in solution and optionally remove them.
    Handles nested span tags properly using a stack-based approach.
    
    Args:
        solution: The LLM solution text
        url: Problem URL for error reporting
        remove_tags: Whether to remove tags from the solution
        validate_tags: Whether to validate tag syntax and log warnings
        
    Returns:
        Tuple of (processed_solution, is_valid)
    """
    # Early exit if validation is disabled - just return solution as-is
    if not validate_tags:
        return solution, True

    # Extract all span tags with proper nesting handling
    span_tags = _extract_nested_span_tags(solution)
    
    is_valid = True
    
    # Validate each tag
    for tag_info in span_tags:
        class_attr = tag_info['class']
        fallacy_names = class_attr.strip().split()
        
        if not fallacy_names:
            # Empty class attribute
            if validate_tags:
                logger.warning(f"Invalid tag syntax in solution for URL: {url}")
                logger.warning(f"Found span with empty class attribute")
            is_valid = False
            continue
        
        # Check each fallacy name follows the dash-separated format
        for fallacy_name in fallacy_names:
            # Fallacy names should contain only lowercase letters, digits, and dashes
            # and should not start or end with a dash
            if not re.match(r'^[a-z0-9]+(-[a-z0-9]+)*$', fallacy_name):
                if validate_tags:
                    logger.warning(f"Invalid tag syntax in solution for URL: {url}")
                    logger.warning(f"Found invalid fallacy name '{fallacy_name}' in class='{class_attr}'")
                    logger.warning(f"Fallacy names should use lowercase letters, digits, and dashes (e.g., 'proof-by-example')")
                is_valid = False
    
    # Process the solution based on remove_tags flag
    if remove_tags:
        processed_solution = _remove_nested_span_tags(solution)
    else:
        # Keep the solution as-is
        processed_solution = solution
    
    return processed_solution, is_valid


def _extract_nested_span_tags(text: str) -> List[dict]:
    """
    Extract all span tags with class attributes, handling nested tags properly.
    
    Args:
        text: The text containing span tags
        
    Returns:
        List of dictionaries with tag information
    """
    tags = []
    stack = []
    i = 0
    
    while i < len(text):
        # Look for opening span tag
        if text[i:i+5].lower() == '<span':
            # Find the end of the opening tag
            tag_end = text.find('>', i)
            if tag_end == -1:
                i += 1
                continue
            
            # Extract the full opening tag
            opening_tag = text[i:tag_end+1]
            
            # Extract class attribute
            class_match = re.search(r'class\s*=\s*"([^"]*)"', opening_tag, re.IGNORECASE)
            if class_match:
                class_attr = class_match.group(1)
                
                # Push onto stack
                stack.append({
                    'start': i,
                    'tag_end': tag_end + 1,
                    'class': class_attr,
                    'depth': len(stack)
                })
            
            i = tag_end + 1
            
        # Look for closing span tag
        elif text[i:i+7].lower() == '</span>':
            if stack:
                # Pop from stack and record the complete tag
                tag_info = stack.pop()
                tag_info['end'] = i + 7
                tag_info['content'] = text[tag_info['tag_end']:i]
                tag_info['full_tag'] = text[tag_info['start']:tag_info['end']]
                tags.append(tag_info)
            
            i += 7
        else:
            i += 1
    
    return tags


def _remove_nested_span_tags(text: str) -> str:
    """
    Remove all span tags from text while preserving content, handling nested tags.
    Uses a recursive approach to ensure all nested tags are removed.
    
    Args:
        text: The text containing span tags
        
    Returns:
        Text with span tags removed but content preserved
    """
    # Keep removing tags until no more are found
    while True:
        # Extract all span tags
        span_tags = _extract_nested_span_tags(text)
        
        if not span_tags:
            # No more tags to remove
            break
        
        # Sort by start position in reverse order to avoid index shifting issues
        span_tags.sort(key=lambda x: x['start'], reverse=True)
        
        # Remove tags from end to beginning to maintain correct indices
        for tag_info in span_tags:
            # Replace the full tag with just its content
            text = text[:tag_info['start']] + tag_info['content'] + text[tag_info['end']:]
    
    return text


def validate_error_tags(solution: str, validate_tags: bool = True) -> Tuple[bool, List[str]]:
    """
    Validate error tags in a solution for proper syntax.
    
    Args:
        solution: The solution text to validate
        validate_tags: Whether to actually validate and log warnings
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    # Early exit if validation is disabled
    if not validate_tags:
        return True, []
        
    # Use the main validation function
    _, is_valid = validate_and_process_tags(solution, "", remove_tags=False, validate_tags=validate_tags)
    
    if is_valid:
        return True, []
    else:
        return False, ["Invalid tag syntax found"]


def process_solution_tags(solution: str, remove_tags: bool = False, validate_tags: bool = True) -> str:
    """
    Process solution tags based on remove_tags parameter.
    
    Args:
        solution: The solution text (may contain error tags)
        remove_tags: Whether to remove error tags from the solution
        validate_tags: Whether to validate tag syntax and log warnings
        
    Returns:
        Processed solution text
    """
    # Early exit if validation is disabled and we're not removing tags - just return as-is
    if not validate_tags and not remove_tags:
        return solution
        
    processed_solution, _ = validate_and_process_tags(solution, "", remove_tags=remove_tags, validate_tags=validate_tags)
    return processed_solution


def extract_error_types(solution: str) -> List[str]:
    """
    Extract all error types from tags in a solution.
    Handles nested span tags properly.
    
    Args:
        solution: The solution text containing error tags
        
    Returns:
        List of unique error types found
    """
    span_tags = _extract_nested_span_tags(solution)
    
    error_types = set()
    for tag_info in span_tags:
        class_names = tag_info['class'].split()
        error_types.update(class_names)
    
    return sorted(list(error_types))


def count_error_tags(solution: str) -> int:
    """
    Count the number of error tags in a solution.
    Handles nested span tags properly.
    
    Args:
        solution: The solution text
        
    Returns:
        Number of error tags found
    """
    span_tags = _extract_nested_span_tags(solution)
    return len(span_tags)


def has_error_tags(solution: str) -> bool:
    """
    Check if a solution contains any error tags.
    
    Args:
        solution: The solution text
        
    Returns:
        True if error tags are found, False otherwise
    """
    return count_error_tags(solution) > 0 