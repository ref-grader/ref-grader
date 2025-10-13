"""
Problem Data Model

Contains the data structure for representing a math olympiad problem
with all associated solutions and metadata.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional


@dataclass
class ProblemData:
    """Data structure for a math olympiad problem with support for multiple student solutions.
    
    Attributes:
        problem_id: Unique identifier for the problem
        problem_statement: The mathematical problem statement
        expert_solutions: List of expert/reference solutions
        student_solutions: Dictionary mapping student IDs to their solutions {"S1": "solution text"}
        problem_metadata: Metadata about the problem itself (url, mongo_id, tags, etc.)
        student_metadata: Metadata for each student solution {"S1": {correctness, final_comments, etc.}}
    """
    problem_id: str
    problem_statement: str
    expert_solutions: List[str]
    student_solutions: Dict[str, str] = field(default_factory=dict)
    problem_metadata: Dict[str, Any] = field(default_factory=dict)
    student_metadata: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate the problem data after initialization."""
        if not self.problem_id:
            raise ValueError("Problem ID cannot be empty")
        if not self.problem_statement:
            raise ValueError("Problem statement cannot be empty")
        if not self.expert_solutions:
            raise ValueError("Expert solutions list cannot be empty")
    
    # Backward compatibility properties
    @property
    def student_solution(self) -> str:
        """Get the first student solution for backward compatibility."""
        if self.student_solutions:
            return list(self.student_solutions.values())[0]
        return ""
    
    @property
    def metadata(self) -> Dict[str, Any]:
        """Get combined metadata for backward compatibility."""
        combined = self.problem_metadata.copy()
        if self.student_metadata and "S1" in self.student_metadata:
            combined.update(self.student_metadata["S1"])
        return combined
    
    @property 
    def expert_count(self) -> int:
        """Number of expert solutions available."""
        return len(self.expert_solutions)
    
    @property
    def student_count(self) -> int:
        """Number of student solutions available."""
        return len(self.student_solutions)
    
    def add_student_solution(self, solution: str, metadata: Dict[str, Any] = None) -> str:
        """Add a new student solution and return its ID."""
        # Find next available student ID
        existing_ids = [int(sid[1:]) for sid in self.student_solutions.keys() if sid.startswith('S')]
        next_id = max(existing_ids, default=0) + 1
        student_id = f"S{next_id}"
        
        self.student_solutions[student_id] = solution
        if metadata:
            self.student_metadata[student_id] = metadata
        
        return student_id
    
    def has_metadata(self, key: str) -> bool:
        """Check if a metadata key exists (backward compatibility)."""
        return key in self.metadata
    
    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Get a metadata value with optional default (backward compatibility)."""
        return self.metadata.get(key, default)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert the ProblemData to a dictionary format.
        
        Returns:
            Dictionary representation of the problem data
        """
        return {
            "problem_id": self.problem_id,
            "problem_statement": self.problem_statement,
            "expert_solutions": self.expert_solutions,
            "student_solutions": self.student_solutions,
            "problem_metadata": self.problem_metadata,
            "student_metadata": self.student_metadata
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ProblemData':
        """Create a ProblemData instance from a dictionary.
        
        Handles both old and new format for backward compatibility.
        
        Args:
            data: Dictionary containing problem data
            
        Returns:
            ProblemData instance
        """
        # Check if this is new format (has student_solutions) or old format
        if 'student_solutions' in data:
            # New format
            return cls(
                problem_id=data.get("problem_id", ""),
                problem_statement=data.get("problem_statement", ""),
                expert_solutions=data.get("expert_solutions", []),
                student_solutions=data.get("student_solutions", {}),
                problem_metadata=data.get("problem_metadata", {}),
                student_metadata=data.get("student_metadata", {})
            )
        else:
            # Old format - migrate to new structure
            instance = cls(
                problem_id=data.get("problem_id", ""),
                problem_statement=data.get("problem_statement", ""),
                expert_solutions=data.get("expert_solutions", [])
            )
            
            # Add single student solution as S1
            if 'student_solution' in data and data['student_solution']:
                instance.student_solutions['S1'] = data['student_solution']
            
            # Split metadata between problem and student
            old_metadata = data.get('metadata', {})
            student_specific_fields = {
                'correctness', 'thought_tokens', 'final_comments', 
                'tag_errors', 'valid_tag_syntax', 'model_final_answer',
                'grade', 'run', 'model'
            }
            
            student_meta = {}
            problem_meta = {}
            
            for key, value in old_metadata.items():
                if key in student_specific_fields:
                    student_meta[key] = value
                else:
                    problem_meta[key] = value
            
            instance.problem_metadata = problem_meta
            if student_meta and instance.student_solutions:
                instance.student_metadata['S1'] = student_meta
            
            return instance 