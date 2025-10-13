"""
Grading Result Models

Contains data structures for representing grading results and workflow outputs.
"""

from dataclasses import dataclass
from typing import Dict, Any, Optional
from datetime import datetime


@dataclass
class WorkflowConfig:
    """Configuration for a specific workflow execution."""
    workflow_type: str
    solution_analysis_type: Optional[str] = None
    rubric_design_type: Optional[str] = None
    remove_tags: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary format."""
        return {
            'workflow': self.workflow_type,
            'solution_analysis': self.solution_analysis_type,
            'rubric_design': self.rubric_design_type,
            'remove_tags': self.remove_tags
        }


@dataclass 
class GradingResult:
    """Result structure for a single grading operation.
    
    Attributes:
        problem_id: Identifier of the graded problem
        workflow: Type of workflow used (e.g., 'main_5_stage')
        grade: The grading result dictionary
        config: Configuration used for grading
        error: Error message if grading failed
        execution_time: Time taken to complete grading in seconds
    """
    problem_id: str
    workflow: str
    grade: Dict[str, Any]
    config: Dict[str, Any]
    error: Optional[str] = None
    execution_time: float = 0.0
    
    def __post_init__(self):
        """Validate the grading result after initialization."""
        if not self.problem_id:
            raise ValueError("Problem ID cannot be empty")
        if not self.workflow:
            raise ValueError("Workflow type cannot be empty")
        if self.grade is None:
            self.grade = {}
        if self.config is None:
            self.config = {}
    
    @property
    def is_successful(self) -> bool:
        """Check if grading was successful (no errors)."""
        return self.error is None
    
    @property
    def has_grade(self) -> bool:
        """Check if a grade was produced."""
        return bool(self.grade)
    
    def get_score(self) -> Optional[int]:
        """Extract numeric score from grade if available."""
        if not self.has_grade or not self.is_successful:
            return None
        
        score_value = self.grade.get('score', '')
        
        # Handle new integer format
        if isinstance(score_value, int):
            return score_value
        
        # Handle old string format for backwards compatibility
        if isinstance(score_value, str) and 'Score:' in score_value:
            try:
                # Extract score from format like "Score: X/7"
                score_part = score_value.split('/')[0].split(':')[1].strip()
                return int(score_part)
            except (ValueError, IndexError):
                return None
        
        # Try to convert string directly to int
        if isinstance(score_value, str):
            try:
                return int(score_value)
            except ValueError:
                return None
        
        return None
    
    def get_justification_length(self) -> int:
        """Get length of justification text."""
        if not self.has_grade:
            return 0
        return len(self.grade.get('justification', ''))


@dataclass
class WorkflowConfig:
    """Configuration for a specific workflow execution.
    
    Attributes:
        workflow_type: Type of workflow ('main_5_stage', '3_stage', etc.)
        solution_analysis: Type of solution analysis (for 5-stage workflow)
        rubric_design: Type of rubric design (for 5-stage workflow)
        remove_tags: Whether to remove error tags from solutions
    """
    workflow_type: str
    solution_analysis: Optional[str] = None
    rubric_design: Optional[str] = None
    remove_tags: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        config = {'workflow': self.workflow_type}
        if self.solution_analysis:
            config['solution_analysis'] = self.solution_analysis
        if self.rubric_design:
            config['rubric_design'] = self.rubric_design
        if self.remove_tags:
            config['remove_tags'] = self.remove_tags
        return config


@dataclass 
class StageResult:
    """Result from an individual grading stage.
    
    Attributes:
        stage_name: Name of the stage
        inputs: Input data for the stage
        output: Output produced by the stage
        model_name: Name of the model used
        execution_time: Time taken for stage execution
        cached: Whether result was retrieved from cache
    """
    stage_name: str
    inputs: Dict[str, Any]
    output: Any
    model_name: str
    execution_time: float = 0.0
    cached: bool = False
    created_at: Optional[datetime] = None
    
    def __post_init__(self):
        """Set creation timestamp if not provided."""
        if self.created_at is None:
            self.created_at = datetime.now() 