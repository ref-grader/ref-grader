"""
Hydra Configuration Management

Utilities for working with Hydra configurations and converting them
to internal workflow configurations.
"""

import os
from typing import List, Dict, Any
from omegaconf import DictConfig, OmegaConf
from ..data_structures.enums import GraderType, ReferenceSelectionType, ErrorAnalysisType


def load_schemas_from_file(schemas_path: str = "config/schemas.yaml") -> Dict[str, Any]:
    """
    Load schema definitions from the central schemas file.
    
    Args:
        schemas_path: Path to the schemas.yaml file
        
    Returns:
        Dictionary containing all schema definitions
    """
    if not os.path.exists(schemas_path):
        print(f"Warning: Schema file {schemas_path} not found, using empty schemas")
        return {}
    
    try:
        schemas_config = OmegaConf.load(schemas_path)
        return OmegaConf.to_container(schemas_config, resolve=True)
    except Exception as e:
        print(f"Error loading schemas from {schemas_path}: {e}")
        return {}


def merge_schemas_into_config(cfg: DictConfig, schemas_path: str = "config/schemas.yaml") -> DictConfig:
    """
    Merge schemas from central file into the configuration.
    
    Args:
        cfg: Hydra configuration object
        schemas_path: Path to the schemas.yaml file
        
    Returns:
        Configuration with merged schemas
    """
    schemas = load_schemas_from_file(schemas_path)
    
    if schemas and 'schemas' in schemas:
        # Convert to mutable config
        cfg_dict = OmegaConf.to_container(cfg, resolve=True)
        
        # Merge schemas
        if 'schemas' not in cfg_dict:
            cfg_dict['schemas'] = {}
        
        cfg_dict['schemas'].update(schemas['schemas'])
        
        # Convert back to DictConfig
        return OmegaConf.create(cfg_dict)
    
    return cfg


def get_workflow_configs(cfg: DictConfig) -> List[Dict[str, Any]]:
    """
    Convert Hydra config to workflow configurations.
    
    Args:
        cfg: Hydra configuration object
        
    Returns:
        List of workflow configuration dictionaries
    """
    workflow_configs = []
    
    # Add main 5-stage workflows if enabled
    if cfg.workflows.main_5_stage.enabled:
        for config_combo in cfg.workflows.main_5_stage.configurations:
            # Parse grader type if specified, default to FLEXIBLE for backward compatibility
            grader_value = getattr(config_combo, 'grader', 'FLEXIBLE')
            try:
                grader_type = GraderType(grader_value)
            except ValueError:
                # Default to FLEXIBLE if invalid value
                grader_type = GraderType.FLEXIBLE
            
            workflow_configs.append({
                'workflow': 'main_5_stage',
                'solution_analysis': config_combo.solution_analysis,
                'rubric_design': config_combo.rubric_design,
                'grader': grader_type
            })
    
    # Add main 6-stage workflows if enabled
    if hasattr(cfg.workflows, 'main_6_stage') and cfg.workflows.main_6_stage.enabled:
        for config_combo in cfg.workflows.main_6_stage.configurations:
            workflow_configs.append({
                'workflow': 'main_6_stage',
                'solution_analysis': config_combo.solution_analysis,
                'rubric_design': config_combo.rubric_design
            })
    
    # Add 3-stage workflow if enabled
    if cfg.workflows.three_stage.enabled:
        # Check if configurations are specified for reference selection ablations
        if hasattr(cfg.workflows.three_stage, 'configurations') and cfg.workflows.three_stage.configurations:
            for config_combo in cfg.workflows.three_stage.configurations:
                # Parse reference selection type if specified, default to MOST_SIMILAR for backward compatibility
                reference_selection_value = getattr(config_combo, 'reference_selection', 'MOST_SIMILAR')
                try:
                    reference_selection = ReferenceSelectionType(reference_selection_value)
                except ValueError:
                    # Default to MOST_SIMILAR if invalid value
                    reference_selection = ReferenceSelectionType.MOST_SIMILAR
                
                workflow_configs.append({
                    'workflow': '3_stage',
                    'reference_selection': reference_selection
                })
        else:
            # Default configuration without reference selection (backward compatibility)
            workflow_configs.append({
                'workflow': '3_stage',
                'reference_selection': ReferenceSelectionType.MOST_SIMILAR
            })
    
    # Add absolute grader if enabled
    if cfg.workflows.absolute_grader.enabled:
        workflow_configs.append({
            'workflow': 'absolute_1_stage'
        })
    
    # Add error analysis workflow if enabled
    if hasattr(cfg.workflows, 'error_analysis') and cfg.workflows.error_analysis.enabled:
        # Check if configurations are specified for different analysis types
        if hasattr(cfg.workflows.error_analysis, 'configurations') and cfg.workflows.error_analysis.configurations:
            for config_combo in cfg.workflows.error_analysis.configurations:
                # Parse analysis type if specified, default to WITH_SCORE
                analysis_type_value = getattr(config_combo, 'analysis_type', 'with_score')
                try:
                    analysis_type = ErrorAnalysisType(analysis_type_value)
                except ValueError:
                    # Default to WITH_SCORE if invalid value
                    analysis_type = ErrorAnalysisType.WITH_SCORE
                
                workflow_configs.append({
                    'workflow': 'error_analysis',
                    'analysis_type': analysis_type
                })
        else:
            # Default configuration without specific analysis type (backward compatibility)
            workflow_configs.append({
                'workflow': 'error_analysis',
                'analysis_type': ErrorAnalysisType.WITH_SCORE
            })
    
    return workflow_configs


def create_config_manager(cfg: DictConfig) -> Dict[str, Any]:
    """
    Create a configuration manager from Hydra config.
    
    Args:
        cfg: Hydra configuration object
        
    Returns:
        Configuration manager dictionary
    """
    # Merge schemas from central file
    cfg_with_schemas = merge_schemas_into_config(cfg)
    
    # Extract API config
    api_config = {}
    if hasattr(cfg_with_schemas.model, 'api_config'):
        api_config = dict(cfg_with_schemas.model.api_config)
    
    # Convert to container to include schemas
    full_config_dict = OmegaConf.to_container(cfg_with_schemas, resolve=True)
    
    return {
        'model_name': cfg_with_schemas.model.name,
        'api_config': api_config,
        'cache_enabled': cfg_with_schemas.cache.enabled,
        'remove_tags': cfg_with_schemas.get('remove_tags', False),
        'enable_tag_validation': cfg_with_schemas.get('enable_tag_validation', True),
        'input_config': dict(cfg_with_schemas.input),
        'output_config': dict(cfg_with_schemas.output),
        'execution_config': dict(cfg_with_schemas.execution),
        'workflow_configs': get_workflow_configs(cfg_with_schemas),
        'schemas': full_config_dict.get('schemas', {}),  # Include schemas in the config,
        'sampling': dict(cfg_with_schemas.sampling)
    }


def validate_hydra_config(cfg: DictConfig) -> List[str]:
    """
    Validate Hydra configuration for common issues.
    
    Args:
        cfg: Hydra configuration object
        
    Returns:
        List of validation errors (empty if valid)
    """
    errors = []
    
    # Check required sections
    required_sections = ['model', 'input', 'output', 'workflows']
    for section in required_sections:
        if not hasattr(cfg, section):
            errors.append(f"Missing required configuration section: {section}")
    
    # Check model configuration
    if hasattr(cfg, 'model'):
        if not hasattr(cfg.model, 'name'):
            errors.append("Model name not specified")
    
    # Check input configuration
    if hasattr(cfg, 'input'):
        if not hasattr(cfg.input, 'type'):
            errors.append("Input type not specified")
        elif cfg.input.type not in ['json', 'directory', 'pysondb', 'excel', 'excel_mongo']:
            errors.append(f"Invalid input type: {cfg.input.type}")
        
        if not hasattr(cfg.input, 'path'):
            errors.append("Input path not specified")
    
    # Check that at least one workflow is enabled
    if hasattr(cfg, 'workflows'):
        workflows_enabled = False
        if hasattr(cfg.workflows, 'main_5_stage') and cfg.workflows.main_5_stage.enabled:
            workflows_enabled = True
        if hasattr(cfg.workflows, 'main_6_stage') and cfg.workflows.main_6_stage.enabled:
            workflows_enabled = True
        if hasattr(cfg.workflows, 'three_stage') and cfg.workflows.three_stage.enabled:
            workflows_enabled = True
        if hasattr(cfg.workflows, 'absolute_grader') and cfg.workflows.absolute_grader.enabled:
            workflows_enabled = True
        if hasattr(cfg.workflows, 'error_analysis') and cfg.workflows.error_analysis.enabled:
            workflows_enabled = True
        
        if not workflows_enabled:
            errors.append("No workflows are enabled")
    
    return errors


def get_config_name_from_hydra() -> str:
    """
    Get the configuration name from Hydra runtime configuration.
    
    Returns:
        Configuration name, defaults to "grading" if not available
    """
    try:
        from hydra.core.hydra_config import HydraConfig
        hydra_cfg = HydraConfig.get()
        return hydra_cfg.job.config_name if hydra_cfg.job.config_name else "grading"
    except Exception:
        return "grading" 