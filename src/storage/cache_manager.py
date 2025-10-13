"""
Cache Manager

Manages caching and storage of intermediate results, problem data,
and stage caching using PysonDB.
"""

import json
import os
from pathlib import Path
from typing import Dict, Any, List, Optional, Union
from datetime import datetime
import hashlib
import traceback

from pysondb import getDb

from ..data_structures.problem import ProblemData
from ..data_structures.grading import GradingResult
from ..data_structures.enums import SolutionAnalysisType, RubricDesignType
from ..utils.caching import generate_unified_stage_key


class PysonDBManager:
    """
    Database manager for caching intermediate results and storing problem data.
    
    Provides a unified interface for:
    - Stage-level caching with input-sensitive keys
    - Problem data storage and retrieval
    - Batch processing support
    - Statistics and analysis
    
    Features in-memory caching for accelerated operations while maintaining
    disk persistence for reliability.
    """
    
    def __init__(self, db_path: str):
        """
        Initialize PysonDB manager with in-memory caching.
        
        Args:
            db_path: Path to the PysonDB database file
        """
        self.db_path = db_path
        self.db = getDb(db_path)
        
        # In-memory cache for fast access
        self._memory_cache: Dict[str, Dict] = {}  # doc_id -> document
        self._problem_id_to_doc_id: Dict[str, str] = {}  # problem_id -> doc_id
        self._cache_loaded = False
        
        # Load existing data into memory
        self._load_into_memory()
    
    def _make_json_serializable(self, obj: Any) -> Any:
        """
        Convert objects to JSON-serializable format, especially handling enums.
        
        Args:
            obj: Object to make serializable
            
        Returns:
            JSON-serializable version of the object
        """
        if hasattr(obj, 'value'):  # Enum objects have a 'value' attribute
            return obj.value
        elif isinstance(obj, dict):
            return {key: self._make_json_serializable(value) for key, value in obj.items()}
        elif isinstance(obj, (list, tuple)):
            return [self._make_json_serializable(item) for item in obj]
        else:
            return obj
    
    def _load_into_memory(self) -> None:
        """Load all data from disk into memory cache."""
        try:
            all_data = self.db.getAll()
            self._memory_cache.clear()
            self._problem_id_to_doc_id.clear()
            
            for doc in all_data:
                doc_id = str(doc["id"])
                self._memory_cache[doc_id] = doc
                
                if "problem_id" in doc:
                    self._problem_id_to_doc_id[doc["problem_id"]] = doc_id
            
            self._cache_loaded = True
            print(f"Loaded {len(all_data)} documents into memory cache")
            
        except Exception as e:
            print(f"Error loading data into memory: {e}")
            self._cache_loaded = False
    
    def _update_memory_cache(self, doc_id: str, document: Dict) -> None:
        """Update memory cache with new/modified document."""
        self._memory_cache[doc_id] = document.copy()
        
        if "problem_id" in document:
            self._problem_id_to_doc_id[document["problem_id"]] = doc_id
    
    def _remove_from_memory_cache(self, doc_id: str) -> None:
        """Remove document from memory cache."""
        if doc_id in self._memory_cache:
            doc = self._memory_cache[doc_id]
            if "problem_id" in doc:
                problem_id = doc["problem_id"]
                if problem_id in self._problem_id_to_doc_id:
                    del self._problem_id_to_doc_id[problem_id]
            del self._memory_cache[doc_id]
    
    def _get_from_memory_by_problem_id(self, problem_id: str) -> Optional[Dict]:
        """Fast lookup by problem_id using memory cache."""
        if not self._cache_loaded:
            return None
        
        doc_id = self._problem_id_to_doc_id.get(problem_id)
        if doc_id and doc_id in self._memory_cache:
            return self._memory_cache[doc_id].copy()
        return None
    
    def _get_all_from_memory(self) -> List[Dict]:
        """Get all documents from memory cache."""
        if not self._cache_loaded:
            return []
        return [doc.copy() for doc in self._memory_cache.values()]
    
    def refresh_cache(self) -> None:
        """Refresh in-memory cache from disk (useful if external changes occurred)."""
        self._load_into_memory()
    
    def save_problem_data(self, problem_data: ProblemData, all_results: List[GradingResult], 
                         batch_timestamp: str) -> None:
        """
        Save all data for a single problem as one JSON document.
        
        Args:
            problem_data: The problem data
            all_results: List of grading results for this problem
            batch_timestamp: Timestamp of the batch this problem belongs to
        """
        try:
            # Create the document structure
            document = {
                "problem_id": problem_data.problem_id,
                "batch_timestamp": batch_timestamp,
                "problem_data": problem_data.to_dict(),
                "grading_results": [result.to_dict() for result in all_results],
                "stage_cache": {},  # Will be populated by stage methods
                "created_at": datetime.now().isoformat(),
                "total_workflows": len(all_results),
                "successful_workflows": len([r for r in all_results if r.error is None]),
                "failed_workflows": len([r for r in all_results if r.error is not None])
            }
            
            # Check if problem already exists (first check memory cache)
            existing_doc = self._get_from_memory_by_problem_id(problem_data.problem_id)
            
            if existing_doc:
                # Update existing record, preserving stage cache
                document["stage_cache"] = existing_doc.get("stage_cache", {})
                document["id"] = existing_doc["id"]  # Preserve the ID
                self.db.updateById(existing_doc["id"], document)
                self._update_memory_cache(str(existing_doc["id"]), document)
                print(f"Updated existing record for problem {problem_data.problem_id}")
            else:
                # Add new record
                result = self.db.add(document)
                # PysonDB returns the document with ID after adding
                if isinstance(result, dict) and "id" in result:
                    self._update_memory_cache(str(result["id"]), result)
                else:
                    # Fallback: refresh cache to get the new document
                    self.refresh_cache()
                print(f"Added new record for problem {problem_data.problem_id}")
                
        except Exception as e:
            print(f"Error saving problem data for {problem_data.problem_id}: {e}")
            raise
    
    def save_stage_result(self, problem_id: str, stage_name: str, stage_inputs: Dict, 
                         stage_output: Any, model_name: str, entity_id: str = None) -> None:
        """
        Save a stage result within a specific problem document, organized by model and entity.
        
        Args:
            problem_id: ID of the problem
            stage_name: Name of the stage
            stage_inputs: Input parameters for the stage
            stage_output: Output produced by the stage
            model_name: Name of the model used
            entity_id: Entity identifier (S1, S2, C1, C2, etc.) or None for stages without entity separation
        """
        try:
            # Convert enum objects to their string values for JSON serialization
            serializable_inputs = self._make_json_serializable(stage_inputs)
            
            # Create stage result data
            stage_data = {
                "inputs_hash": hashlib.md5(json.dumps(serializable_inputs, sort_keys=True).encode()).hexdigest(),
                "stage_inputs": serializable_inputs,
                "result": stage_output,
                "created_at": datetime.now().isoformat()
            }
            
            # Find the problem document (check memory cache first)
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            
            if problem_doc:
                # Update the stage_cache in the existing document
                if "stage_cache" not in problem_doc:
                    problem_doc["stage_cache"] = {}
                
                # Organize by model name first, then by stage name
                if model_name not in problem_doc["stage_cache"]:
                    problem_doc["stage_cache"][model_name] = {}
                
                if stage_name not in problem_doc["stage_cache"][model_name]:
                    problem_doc["stage_cache"][model_name][stage_name] = {}
                
                # For stages without entity separation (like clustering), save directly
                if entity_id is None:
                    problem_doc["stage_cache"][model_name][stage_name] = stage_data
                else:
                    # For stages with entity separation, save under entity_id
                    problem_doc["stage_cache"][model_name][stage_name][entity_id] = stage_data
                
                # Update both disk and memory
                self.db.updateById(problem_doc["id"], problem_doc)
                self._update_memory_cache(str(problem_doc["id"]), problem_doc)
                
                entity_info = f" for {entity_id}" if entity_id else ""
                print(f"Saved stage result for {stage_name}{entity_info} ({model_name}) in problem {problem_id}")
            else:
                print(f"Warning: Problem {problem_id} not found, cannot save stage result")
                
        except Exception as e:
            print(f"Error saving stage result for {problem_id}/{stage_name}: {e}")
            raise

    def save_sampling_results(self, problem_id: str, stage_name: str, stage_inputs: Dict, 
                             sampling_results: List[Any], model_name: str, entity_id: str = None) -> None:
        """
        Save sampling results for a stage within the existing stage cache structure.
        
        Args:
            problem_id: ID of the problem
            stage_name: Name of the stage
            stage_inputs: Input parameters for the stage (same as original stage)
            sampling_results: List of additional sample results
            model_name: Name of the model used
            entity_id: Entity identifier (S1, S2, C1, C2, etc.) or None for stages without entity separation
        """
        try:
            # Find the problem document
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            
            if problem_doc and "stage_cache" in problem_doc:
                # Check if the stage exists
                if (model_name in problem_doc["stage_cache"] and 
                    stage_name in problem_doc["stage_cache"][model_name]):
                    
                    # Find the correct stage entry
                    if entity_id is None:
                        # Stage without entity separation
                        stage_entry = problem_doc["stage_cache"][model_name][stage_name]
                    else:
                        # Stage with entity separation
                        if entity_id in problem_doc["stage_cache"][model_name][stage_name]:
                            stage_entry = problem_doc["stage_cache"][model_name][stage_name][entity_id]
                        else:
                            print(f"Warning: Entity {entity_id} not found in stage {stage_name}, cannot save sampling results")
                            return
                    
                    # Add sampling_results to the existing stage data
                    stage_entry["sampling_results"] = sampling_results
                    stage_entry["num_samples"] = len(sampling_results) + 1  # +1 for original result
                    stage_entry["sampling_timestamp"] = datetime.now().isoformat()
                    
                    # Update both disk and memory
                    self.db.updateById(problem_doc["id"], problem_doc)
                    self._update_memory_cache(str(problem_doc["id"]), problem_doc)
                    
                    entity_info = f" for {entity_id}" if entity_id else ""
                    print(f"Saved {len(sampling_results)} sampling results for {stage_name}{entity_info} ({model_name}) in problem {problem_id}")
                else:
                    print(f"Warning: Stage {stage_name} not found for model {model_name}, cannot save sampling results")
            else:
                print(f"Warning: Problem {problem_id} not found, cannot save sampling results")
                
        except Exception as e:
            print(f"Error saving sampling results for {problem_id}/{stage_name}: {e}")
            raise
    
    def get_stage_result(self, problem_id: str, stage_name: str, stage_inputs: Dict, 
                        model_name: str, entity_id: str = None) -> Optional[Any]:
        """
        Retrieve a stage result from a specific problem document, organized by model and entity.
        
        Args:
            problem_id: ID of the problem
            stage_name: Name of the stage
            stage_inputs: Input parameters to match
            model_name: Name of the model
            entity_id: Entity identifier (S1, S2, C1, C2, etc.) or None for stages without entity separation
            
        Returns:
            Stage result if found and inputs match, None otherwise
        """
        try:
            # Find the problem document (use memory cache for fast lookup)
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            
            if not problem_doc:
                return None
            
            stage_cache = problem_doc.get("stage_cache", {})
            
            # Check if model exists in cache
            if model_name not in stage_cache:
                return None
            
            model_cache = stage_cache[model_name]
            
            # Check if stage exists for this model
            if stage_name not in model_cache:
                return None
            
            # For stages without entity separation (like clustering)
            if entity_id is None:
                stage_data = model_cache[stage_name]
                # Handle both old format (direct stage data) and new format (entity-organized)
                if isinstance(stage_data, dict) and "result" in stage_data:
                    # Old format or direct storage
                    pass
                else:
                    # New format but no entity_id provided - can't retrieve
                    return None
            else:
                # For stages with entity separation
                if entity_id not in model_cache[stage_name]:
                    return None
                stage_data = model_cache[stage_name][entity_id]
            
            # Check if inputs match (using hash)
            serializable_inputs = self._make_json_serializable(stage_inputs)
            current_inputs_hash = hashlib.md5(json.dumps(serializable_inputs, sort_keys=True).encode()).hexdigest()
            stored_inputs_hash = stage_data.get("inputs_hash")
            
            if current_inputs_hash == stored_inputs_hash:
                entity_info = f" for {entity_id}" if entity_id else ""
                print(f"Found cached stage result for {stage_name}{entity_info} ({model_name}) in problem {problem_id}")
                return stage_data["result"]
            else:
                return None
                
        except Exception as e:
            print(f"Error retrieving stage result for {problem_id}/{stage_name}: {e}")
            return None
    
    def get_problem_data(self, problem_id: str) -> Optional[Dict]:
        """
        Retrieve data for a specific problem.
        
        Args:
            problem_id: ID of the problem
            
        Returns:
            Problem document if found, None otherwise
        """
        try:
            # Use memory cache for fast lookup
            return self._get_from_memory_by_problem_id(problem_id)
        except Exception as e:
            print(f"Error retrieving problem data for {problem_id}: {e}")
            return None
    
    def get_all_problems(self) -> List[Dict]:
        """
        Retrieve all problem data.
        
        Returns:
            List of all problem documents
        """
        try:
            # Use memory cache for fast access
            return self._get_all_from_memory()
        except Exception as e:
            print(f"Error retrieving all problems: {e}")
            return []
    
    def get_problems_by_batch(self, batch_timestamp: str) -> List[Dict]:
        """
        Retrieve all problems from a specific batch.
        
        Args:
            batch_timestamp: Timestamp of the batch
            
        Returns:
            List of problem documents from the batch
        """
        try:
            # Use memory cache and filter by batch_timestamp
            all_problems = self._get_all_from_memory()
            return [p for p in all_problems if p.get("batch_timestamp") == batch_timestamp]
        except Exception as e:
            print(f"Error retrieving problems by batch {batch_timestamp}: {e}")
            return []
    
    def get_stage_statistics(self) -> Dict:
        """
        Get statistics about cached stages across all problems, organized by model.
        
        Returns:
            Dictionary with stage statistics
        """
        try:
            # Use memory cache for fast access
            all_problems = self._get_all_from_memory()
            
            total_stages = 0
            stages_by_model = {}
            stages_by_type = {}
            
            for problem in all_problems:
                stage_cache = problem.get("stage_cache", {})
                
                for model_name, model_cache in stage_cache.items():
                    if model_name not in stages_by_model:
                        stages_by_model[model_name] = {}
                    
                    for stage_name in model_cache.keys():
                        total_stages += 1
                        
                        # Count by model and stage type
                        stages_by_model[model_name][stage_name] = stages_by_model[model_name].get(stage_name, 0) + 1
                        
                        # Count by stage type overall
                        full_stage_key = f"{model_name}:{stage_name}"
                        stages_by_type[full_stage_key] = stages_by_type.get(full_stage_key, 0) + 1
            
            return {
                "total_stages": total_stages,
                "stages_by_model": stages_by_model,
                "stages_by_type": stages_by_type
            }
        except Exception as e:
            print(f"Error getting stage statistics: {e}")
            return {"total_stages": 0, "stages_by_model": {}, "stages_by_type": {}}
    
    def get_intermediate_results(self, problem_id: str, workflow: str, model_name: str, 
                               remove_tags: bool = False, 
                               solution_analysis_type: SolutionAnalysisType = SolutionAnalysisType.PLAIN,
                               rubric_design_type: RubricDesignType = RubricDesignType.PLAIN) -> Dict:
        """
        Reconstruct intermediate results from stage cache for a specific workflow and model.
        
        Args:
            problem_id: ID of the problem
            workflow: Type of workflow
            model_name: Name of the model
            remove_tags: Whether tags were removed
            solution_analysis_type: Type of solution analysis used
            rubric_design_type: Type of rubric design used
            
        Returns:
            Dictionary of intermediate results
        """
        try:
            # Use memory cache for fast lookup
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            if not problem_doc:
                return {}
            
            stage_cache = problem_doc.get("stage_cache", {})
            
            # Check if model exists in cache
            if model_name not in stage_cache:
                return {}
            
            model_cache = stage_cache[model_name]
            intermediate_results = {}
            
            if workflow == "main_5_stage":
                # Reconstruct 5-stage workflow results using unified keys
                stage1_key = generate_unified_stage_key("stage1")
                if stage1_key in model_cache:
                    intermediate_results["stage1_clusters"] = model_cache[stage1_key]["result"]
                
                stage2_key = generate_unified_stage_key("stage2")
                if stage2_key in model_cache:
                    intermediate_results["stage2_match"] = model_cache[stage2_key]["result"]
                
                stage3_key = generate_unified_stage_key("stage3", solution_analysis_type=solution_analysis_type)
                if stage3_key in model_cache:
                    intermediate_results["stage3_analysis"] = model_cache[stage3_key]["result"]
                
                stage4_key = generate_unified_stage_key("stage4", 
                                                       solution_analysis_type=solution_analysis_type,
                                                       rubric_design_type=rubric_design_type)
                if stage4_key in model_cache:
                    intermediate_results["stage4_rubric"] = model_cache[stage4_key]["result"]
                
                stage5_key = generate_unified_stage_key("stage5", 
                                                       rubric_design_type=rubric_design_type,
                                                       remove_tags=remove_tags)
                if stage5_key in model_cache:
                    intermediate_results["stage5_grade"] = model_cache[stage5_key]["result"]
            
            elif workflow == "3_stage":
                # Reconstruct 3-stage workflow results using unified keys
                stage1_key = generate_unified_stage_key("stage1")
                if stage1_key in model_cache:
                    intermediate_results["stage1_clusters"] = model_cache[stage1_key]["result"]
                
                stage2_key = generate_unified_stage_key("stage2")
                if stage2_key in model_cache:
                    intermediate_results["stage2_match"] = model_cache[stage2_key]["result"]
                
                stage3_grade_key = generate_unified_stage_key("stage3_grade", remove_tags=remove_tags)
                if stage3_grade_key in model_cache:
                    intermediate_results["stage3_grade"] = model_cache[stage3_grade_key]["result"]
            
            elif workflow == "absolute_1_stage":
                # Absolute grader using unified keys
                absolute_key = generate_unified_stage_key("absolute_grade", remove_tags=remove_tags)
                if absolute_key in model_cache:
                    intermediate_results["absolute_grade"] = model_cache[absolute_key]["result"]
            
            return intermediate_results
        except Exception as e:
            print(f"Error getting intermediate results for {problem_id}: {e}")
            return {}
    
    def delete_problem(self, problem_id: str) -> bool:
        """
        Delete a specific problem's data.
        
        Args:
            problem_id: ID of the problem to delete
            
        Returns:
            True if deleted successfully, False otherwise
        """
        try:
            # Check memory cache first
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            if problem_doc:
                doc_id = str(problem_doc["id"])
                self.db.deleteById(problem_doc["id"])
                self._remove_from_memory_cache(doc_id)
                print(f"Deleted problem {problem_id}")
                return True
            return False
        except Exception as e:
            print(f"Error deleting problem {problem_id}: {e}")
            return False
    
    def clear_all_data(self) -> None:
        """Clear all data from the database."""
        try:
            self.db.deleteAll()
            # Clear memory cache as well
            self._memory_cache.clear()
            self._problem_id_to_doc_id.clear()
            print("All data cleared from PysonDB and memory cache")
        except Exception as e:
            print(f"Error clearing all data: {e}")
            raise
    
    def clear_stage_cache(self, model_name: str = None) -> None:
        """
        Clear stage cache from all problem documents.
        
        Args:
            model_name: If specified, only clear cache for this model
        """
        try:
            # Use memory cache for faster access
            all_problems = self._get_all_from_memory()
            cleared_count = 0
            
            for problem in all_problems:
                if "stage_cache" in problem and problem["stage_cache"]:
                    modified = False
                    doc_id = str(problem["id"])
                    
                    if model_name:
                        # Clear only specific model's cache
                        if model_name in problem["stage_cache"]:
                            problem["stage_cache"][model_name] = {}
                            modified = True
                    else:
                        # Clear all model caches
                        problem["stage_cache"] = {}
                        modified = True
                    
                    if modified:
                        # Update both disk and memory
                        self.db.updateById(problem["id"], problem)
                        self._update_memory_cache(doc_id, problem)
                        cleared_count += 1
            
            if model_name:
                print(f"Cleared {model_name} stage cache from {cleared_count} problem documents")
            else:
                print(f"Cleared stage cache from {cleared_count} problem documents")
        except Exception as e:
            print(f"Error clearing stage cache: {e}")
            raise
    
    def get_statistics(self) -> Dict:
        """
        Get database statistics.
        
        Returns:
            Dictionary with database statistics
        """
        try:
            # Use memory cache for fast access
            all_data = self._get_all_from_memory()
            if not all_data:
                return {"total_problems": 0, "total_workflows": 0}
            
            total_problems = len(all_data)
            total_workflows = sum(item.get("total_workflows", 0) for item in all_data)
            successful_workflows = sum(item.get("successful_workflows", 0) for item in all_data)
            failed_workflows = sum(item.get("failed_workflows", 0) for item in all_data)
            
            return {
                "total_problems": total_problems,
                "total_workflows": total_workflows,
                "successful_workflows": successful_workflows,
                "failed_workflows": failed_workflows,
                "success_rate": successful_workflows / total_workflows if total_workflows > 0 else 0
            }
        except Exception as e:
            print(f"Error getting database statistics: {e}")
            return {"total_problems": 0, "total_workflows": 0} 

    # =========================================================================
    # SAMPLING SUPPORT METHODS
    # =========================================================================

    def _create_workflow_config_hash(self, workflow_config: Dict[str, Any]) -> str:
        """Create a hash key for a workflow configuration."""
        serializable_config = self._make_json_serializable(workflow_config)
        return hashlib.md5(json.dumps(serializable_config, sort_keys=True).encode()).hexdigest()

    def store_sample(self, problem_id: str, workflow_config: Dict[str, Any], sample_data: Dict[str, Any]) -> None:
        """
        Store a sample result for a specific problem and workflow configuration.
        
        Args:
            problem_id: ID of the problem
            workflow_config: Configuration of the workflow 
            sample_data: Sample result data with metadata
        """
        try:
            # Find the problem document
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            
            if problem_doc:
                # Initialize sampled_results if it doesn't exist
                if "sampled_results" not in problem_doc:
                    problem_doc["sampled_results"] = {}
                
                # Create hash key for workflow configuration
                config_hash = self._create_workflow_config_hash(workflow_config)
                
                # Initialize workflow config entry if it doesn't exist
                if config_hash not in problem_doc["sampled_results"]:
                    problem_doc["sampled_results"][config_hash] = {
                        "workflow_config": workflow_config,
                        "samples": [],
                        "statistics": None
                    }
                
                # Add the sample
                problem_doc["sampled_results"][config_hash]["samples"].append(sample_data)
                
                # Update both disk and memory
                self.db.updateById(problem_doc["id"], problem_doc)
                self._update_memory_cache(str(problem_doc["id"]), problem_doc)
                
                sample_id = sample_data.get("metadata", {}).get("sample_id", "unknown")
                print(f"Stored sample {sample_id} for problem {problem_id}")
            else:
                print(f"Warning: Problem {problem_id} not found, cannot store sample")
                
        except Exception as e:
            print(f"Error storing sample for {problem_id}: {e}")
            raise

    def get_samples(self, problem_id: str, workflow_config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Retrieve all samples for a specific problem and workflow configuration.
        
        Args:
            problem_id: ID of the problem
            workflow_config: Configuration of the workflow
            
        Returns:
            List of sample data
        """
        try:
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            
            if not problem_doc or "sampled_results" not in problem_doc:
                return []
            
            config_hash = self._create_workflow_config_hash(workflow_config)
            
            if config_hash not in problem_doc["sampled_results"]:
                return []
            
            return problem_doc["sampled_results"][config_hash]["samples"]
            
        except Exception as e:
            print(f"Error retrieving samples for {problem_id}: {e}")
            return []

    def store_sample_statistics(self, problem_id: str, workflow_config: Dict[str, Any], 
                               statistics: Dict[str, Any]) -> None:
        """
        Store computed statistics for samples of a workflow configuration.
        
        Args:
            problem_id: ID of the problem
            workflow_config: Configuration of the workflow
            statistics: Computed statistics data
        """
        try:
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            
            if problem_doc:
                # Initialize sampled_results if it doesn't exist
                if "sampled_results" not in problem_doc:
                    problem_doc["sampled_results"] = {}
                
                config_hash = self._create_workflow_config_hash(workflow_config)
                
                # Initialize workflow config entry if it doesn't exist
                if config_hash not in problem_doc["sampled_results"]:
                    problem_doc["sampled_results"][config_hash] = {
                        "workflow_config": workflow_config,
                        "samples": [],
                        "statistics": None
                    }
                
                # Store statistics
                problem_doc["sampled_results"][config_hash]["statistics"] = statistics
                
                # Update both disk and memory
                self.db.updateById(problem_doc["id"], problem_doc)
                self._update_memory_cache(str(problem_doc["id"]), problem_doc)
                
                print(f"Stored sample statistics for problem {problem_id}")
            else:
                print(f"Warning: Problem {problem_id} not found, cannot store statistics")
                
        except Exception as e:
            print(f"Error storing sample statistics for {problem_id}: {e}")
            raise

    def get_sample_statistics(self, problem_id: str, workflow_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Retrieve computed statistics for samples of a workflow configuration.
        
        Args:
            problem_id: ID of the problem
            workflow_config: Configuration of the workflow
            
        Returns:
            Statistics data if available, None otherwise
        """
        try:
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            
            if not problem_doc or "sampled_results" not in problem_doc:
                return None
            
            config_hash = self._create_workflow_config_hash(workflow_config)
            
            if config_hash not in problem_doc["sampled_results"]:
                return None
            
            return problem_doc["sampled_results"][config_hash]["statistics"]
            
        except Exception as e:
            print(f"Error retrieving sample statistics for {problem_id}: {e}")
            return None

    def get_all_sample_data(self, problem_id: str) -> Dict[str, Any]:
        """
        Get all sampling data for a problem.
        
        Args:
            problem_id: ID of the problem
            
        Returns:
            Dictionary containing all sampling data
        """
        try:
            problem_doc = self._get_from_memory_by_problem_id(problem_id)
            
            if not problem_doc or "sampled_results" not in problem_doc:
                return {}
            
            return problem_doc["sampled_results"]
            
        except Exception as e:
            print(f"Error retrieving all sample data for {problem_id}: {e}")
            return {}

    def clear_sample_data(self, problem_id: str = None, workflow_config: Dict[str, Any] = None) -> None:
        """
        Clear sample data. Can clear all samples, samples for a specific problem, 
        or samples for a specific workflow configuration.
        
        Args:
            problem_id: ID of the problem (if None, clears all problems)
            workflow_config: Workflow configuration (if None, clears all configs for the problem)
        """
        try:
            if problem_id:
                # Clear samples for specific problem
                problem_doc = self._get_from_memory_by_problem_id(problem_id)
                if problem_doc and "sampled_results" in problem_doc:
                    if workflow_config:
                        # Clear specific workflow config
                        config_hash = self._create_workflow_config_hash(workflow_config)
                        if config_hash in problem_doc["sampled_results"]:
                            del problem_doc["sampled_results"][config_hash]
                            print(f"Cleared samples for specific workflow in problem {problem_id}")
                    else:
                        # Clear all samples for the problem
                        problem_doc["sampled_results"] = {}
                        print(f"Cleared all samples for problem {problem_id}")
                    
                    # Update both disk and memory
                    self.db.updateById(problem_doc["id"], problem_doc)
                    self._update_memory_cache(str(problem_doc["id"]), problem_doc)
            else:
                # Clear samples from all problems
                all_problems = self._get_all_from_memory()
                cleared_count = 0
                
                for problem in all_problems:
                    if "sampled_results" in problem and problem["sampled_results"]:
                        problem["sampled_results"] = {}
                        doc_id = str(problem["id"])
                        
                        # Update both disk and memory
                        self.db.updateById(problem["id"], problem)
                        self._update_memory_cache(doc_id, problem)
                        cleared_count += 1
                
                print(f"Cleared sample data from {cleared_count} problem documents")
                
        except Exception as e:
            print(f"Error clearing sample data: {e}")
            raise

    # =========================================================================
    # MIGRATION METHODS FOR MULTI-STUDENT SUPPORT
    # =========================================================================

    def migrate_to_multi_student_schema(self) -> None:
        """
        Migrate existing single-student data to multi-student schema.
        
        This migration:
        1. Moves existing student solutions to 'S1' 
        2. Reorganizes stage cache with proper entity separation:
           - Stage 1 (clustering): No entity separation
           - Stage 2 (similarity): Under S1 (student-specific)
           - Stage 3 (analysis): Under cluster ID from stage 2 result (C1, C2, etc.)
           - Stage 4 (rubric): Under cluster ID from stage 2 result (C1, C2, etc.)
           - Stage 5+ (grading): Under S1 (student-specific)
        """
        print("Starting migration to multi-student schema...")
        
        migrated_count = 0
        all_problems = self._get_all_from_memory()
        problems_to_update = []  # Collect all changes in RAM first
        
        for problem in all_problems:
            doc_id = str(problem["id"])
            modified = False
            problem_copy = problem.copy()  # Work on a copy
            
            # 1. Migrate problem_data structure
            if "problem_data" in problem_copy:
                problem_data = problem_copy["problem_data"]
                
                # Check if already migrated
                if "student_solutions" in problem_data:
                    continue
                
                # Convert single student to multi-student format
                if "student_solution" in problem_data:
                    # Move student solution to S1
                    student_solutions = {"S1": problem_data["student_solution"]}
                    problem_data["student_solutions"] = student_solutions
                    del problem_data["student_solution"]
                    
                    # Split metadata
                    old_metadata = problem_data.get("metadata", {})
                    problem_data["problem_metadata"] = {k: v for k, v in old_metadata.items() 
                                                       if k in ["problem_url", "contest", "year", "difficulty"]}
                    problem_data["student_metadata"] = {"S1": {k: v for k, v in old_metadata.items()
                                                              if k not in ["problem_url", "contest", "year", "difficulty"]}}
                    
                    if "metadata" in problem_data:
                        del problem_data["metadata"]
                    
                    modified = True
                
                # 2. Migrate stage cache structure
                if "stage_cache" in problem_copy:
                    stage_cache = problem_copy["stage_cache"]
                    
                    for model_name, model_cache in stage_cache.items():
                        # First, find the cluster from stage 2 similarity results
                        cluster_id = self._determine_cluster_from_similarity(model_cache, model_name, problem_copy.get("problem_id", "unknown"))
                        
                        for stage_name, stage_data in list(model_cache.items()):
                            # Skip if already migrated (has entity structure)
                            if isinstance(stage_data, dict) and any(key.startswith(('S', 'C')) and key[1:].isdigit() for key in stage_data.keys() if isinstance(key, str)):
                                print(f"Skipping {stage_name} - already migrated (has entity structure)")
                                continue
                            
                            # Skip clustering stage (no entity separation needed)
                            if stage_name in ["clustering", "stage1"]:
                                print(f"Skipping {stage_name} - no entity separation needed")
                                continue
                            
                            # Determine stage type based on stage name patterns
                            is_student_stage = False
                            is_cluster_stage = False
                            
                            # Student-specific stages (similarity, grading)
                            student_stage_patterns = [
                                "similarity", "stage2",  # Similarity stages
                                "grading", "stage5",     # Main grading stages  
                                "3stage_grading", "stage3_grade",  # 3-stage grading
                                "absolute_grading", "absolute_grade",  # Absolute grading
                                "error_propagation_analysis",  # Error analysis
                                "grading_with_error_analysis", "stage6_grading_with_analysis",  # 6-stage grading
                                "error_analysis_with_score", "error_analysis_inferred_label", "error_analysis_with_label",  # Error analysis variants
                                "stage5_error_analysis"  # 5-stage error analysis
                            ]
                            
                            for pattern in student_stage_patterns:
                                if stage_name == pattern or stage_name.startswith(f"{pattern}_"):
                                    is_student_stage = True
                                    break
                            
                            # Cluster-specific stages (analysis, rubric)
                            cluster_stage_patterns = [
                                "analysis", "stage3",    # Solution analysis
                                "rubric", "stage4"       # Rubric design
                            ]
                            
                            for pattern in cluster_stage_patterns:
                                if stage_name == pattern or stage_name.startswith(f"{pattern}_"):
                                    is_cluster_stage = True
                                    break
                            
                            # Apply migration based on stage type
                            if is_student_stage:
                                # Student-specific stages - assign to S1
                                model_cache[stage_name] = {"S1": stage_data}
                                modified = True
                                print(f"✓ Migrated {stage_name} → student S1 for problem {problem_copy.get('problem_id', doc_id)}")
                                
                            elif is_cluster_stage:
                                # Cluster-specific stages - assign to determined cluster
                                model_cache[stage_name] = {cluster_id: stage_data}
                                modified = True
                                print(f"✓ Migrated {stage_name} → cluster {cluster_id} for problem {problem_copy.get('problem_id', doc_id)}")
                            
                            else:
                                print(f"⚠️  Unknown stage type: {stage_name} - skipping migration")
            
            if modified:
                problems_to_update.append(problem_copy)
                migrated_count += 1
        
        # Bulk update all modified problems at once
        if problems_to_update:
            print(f"\n🔄 Saving {len(problems_to_update)} migrated problems to database...")
            for problem in problems_to_update:
                self.db.updateById(problem["id"], problem)
                self._update_memory_cache(str(problem["id"]), problem)
            print("✅ Bulk update completed!")
        
        print(f"Migration completed. {migrated_count} problems migrated to multi-student schema.")

    def _determine_cluster_from_similarity(self, model_cache: Dict, model_name: str, problem_id: str) -> str:
        """
        Determine which cluster the analysis/rubric results should belong to based on similarity results.
        
        Returns cluster ID like "C1", "C2", etc.
        """
        try:
            # Look for similarity results in stage2 or similarity
            similarity_stage = None
            if "stage2" in model_cache:
                similarity_stage = model_cache["stage2"]
            elif "similarity" in model_cache:
                similarity_stage = model_cache["similarity"]
            
            if similarity_stage:
                # Handle both old format (direct result) and new format (with S1)
                similarity_result = None
                if isinstance(similarity_stage, dict):
                    if "result" in similarity_stage:
                        # Old format - direct result
                        similarity_result = similarity_stage["result"]
                    elif "S1" in similarity_stage and isinstance(similarity_stage["S1"], dict) and "result" in similarity_stage["S1"]:
                        # New format - under S1
                        similarity_result = similarity_stage["S1"]["result"]
                
                if similarity_result and isinstance(similarity_result, dict) and "closest_rep_id" in similarity_result:
                    cluster_id = similarity_result["closest_rep_id"]
                    # Handle both cases: cluster_id might be "C1" or just "1"
                    if isinstance(cluster_id, str) and cluster_id.startswith("C"):
                        return cluster_id  # Already in correct format like "C1"
                    else:
                        return f"C{cluster_id}"  # Convert number to "C1" format
            
            # Default to C1 if can't determine
            print(f"Warning: Could not determine cluster from similarity results for problem {problem_id}, defaulting to C1")
            return "C1"
            
        except Exception as e:
            print(f"Error determining cluster for problem {problem_id}: {e}")
            return "C1" 