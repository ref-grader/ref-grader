"""
LLM Configuration

Handles LLM model initialization, API configuration, and DSPY setup.
"""

import dspy
from typing import Dict, Any, Optional

from ..utils.validation import validate_model_config


class ModelConfigurationService:
    """Configures and initializes LLM models with DSPY."""
    
    def __init__(self):
        """Initialize the model configuration service."""
        self.configured_model = None
        self.model_name = None
        self.api_config = None
    
    def configure_model(self, model_name: str, api_config: Dict[str, Any]) -> None:
        """
        Configure and initialize a model with DSPY.
        
        Args:
            model_name: Name of the model to configure
            api_config: API configuration parameters
            
        Raises:
            ValueError: If model configuration is invalid
        """
        # Validate configuration (no filtering needed with model-specific configs)
        is_valid, errors = validate_model_config(model_name, api_config)
        if not is_valid:
            raise ValueError(f"Invalid model configuration: {'; '.join(errors)}")
        
        self.model_name = model_name
        self.api_config = api_config.copy()
        
        # Configure DSPY based on model type
        if "gpt" in model_name:
            self._configure_openai_model(model_name, api_config)
        elif "gemini" in model_name:
            self._configure_gemini_model(model_name, api_config)
        else:
            raise ValueError(f"Unsupported model: {model_name}")
        
        print(f"Configured model: {model_name}")
    
    def _filter_api_config(self, model_name: str, api_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Filter API configuration to only include valid parameters for the model type.
        
        Args:
            model_name: Name of the model
            api_config: Original API configuration
            
        Returns:
            Filtered API configuration with only valid parameters
        """
        filtered = {}
        
        if "gpt" in model_name:
            # OpenAI valid parameters
            valid_params = [
                'max_tokens', 'temperature', 'top_p', 
                'frequency_penalty', 'presence_penalty'
            ]
        elif "gemini" in model_name:
            # Gemini valid parameters
            valid_params = [
                'temperature', 'top_p', 'top_k', 'max_output_tokens',
                'thinking_budget', 'structured_output'
            ]
        else:
            # Unknown model, return as-is
            return api_config.copy()
        
        # Filter to only valid parameters
        for param in valid_params:
            if param in api_config:
                filtered[param] = api_config[param]
        
        # Log filtered out parameters
        filtered_out = set(api_config.keys()) - set(filtered.keys())
        if filtered_out:
            print(f"Filtered out invalid parameters for {model_name}: {filtered_out}")
        
        return filtered
    
    def _configure_openai_model(self, model_name: str, api_config: Dict[str, Any]) -> None:
        """Configure OpenAI model with DSPY."""
        openai_kwargs = {}
        
        # Map API config to OpenAI parameters
        param_mapping = {
            'max_tokens': 'max_tokens',
            'temperature': 'temperature',
            'top_p': 'top_p',
            'frequency_penalty': 'frequency_penalty',
            'presence_penalty': 'presence_penalty'
        }
        
        for config_key, openai_key in param_mapping.items():
            if config_key in api_config:
                openai_kwargs[openai_key] = api_config[config_key]
        
        # Use dspy.LM with openai provider prefix (new DSPy API)
        openai_model_name = f"openai/{model_name}"
        lm = dspy.LM(model=openai_model_name, **openai_kwargs)
        dspy.settings.configure(lm=lm)
        self.configured_model = lm
        
        print(f"OpenAI model configured with parameters: {openai_kwargs}")
    
    def _configure_gemini_model(self, model_name: str, api_config: Dict[str, Any]) -> None:
        """Configure Gemini model with DSPY."""
        gemini_kwargs = {}
        
        # Map API config to Gemini parameters (excluding special ones)
        param_mapping = {
            'temperature': 'temperature',
            'top_p': 'top_p',
            'top_k': 'top_k',
            'max_output_tokens': 'max_output_tokens'
        }
        
        for config_key, gemini_key in param_mapping.items():
            if config_key in api_config:
                gemini_kwargs[gemini_key] = api_config[config_key]
        
        # Use dspy.LM with gemini provider prefix (new DSPy API)
        gemini_model_name = f"gemini/{model_name}"
        # Set default max_output_tokens if not specified
        if 'max_output_tokens' not in gemini_kwargs:
            gemini_kwargs['max_output_tokens'] = 8192
        # Also set max_tokens for dspy compatibility
        if 'max_tokens' not in gemini_kwargs:
            gemini_kwargs['max_tokens'] = gemini_kwargs.get('max_output_tokens', 8192)
        lm = dspy.LM(model=gemini_model_name, **gemini_kwargs)
        dspy.settings.configure(lm=lm)
        self.configured_model = lm
        
        # Store special Gemini-specific configs separately
        special_configs = {}
        if 'thinking_budget' in api_config:
            special_configs['thinking_budget'] = api_config['thinking_budget']
        if 'structured_output' in api_config:
            special_configs['structured_output'] = api_config['structured_output']
        
        print(f"Gemini model configured with parameters: {gemini_kwargs}")
        if special_configs:
            print(f"Special configurations: {special_configs}")
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the currently configured model.
        
        Returns:
            Dictionary with model information
        """
        if not self.configured_model:
            return {"status": "not_configured"}
        
        return {
            "status": "configured",
            "model_name": self.model_name,
            "api_config": self.api_config,
            "model_type": "openai" if "gpt" in self.model_name else "gemini"
        }
    
    def is_configured(self) -> bool:
        """Check if a model is currently configured."""
        return self.configured_model is not None
    
    def get_thinking_budget(self) -> Optional[int]:
        """Get thinking budget for Gemini models."""
        if self.api_config and "gemini" in self.model_name:
            return self.api_config.get('thinking_budget')
        return None
    
    def get_structured_output_config(self) -> Optional[Dict[str, Any]]:
        """Get structured output configuration for Gemini models."""
        if self.api_config and "gemini" in self.model_name:
            return self.api_config.get('structured_output')
        return None
    
    def supports_structured_output(self) -> bool:
        """Check if the current model supports structured output."""
        return (self.configured_model is not None and 
                "gemini" in self.model_name and 
                self.get_structured_output_config() is not None)
    
    def supports_thinking_budget(self) -> bool:
        """Check if the current model supports thinking budget."""
        return (self.configured_model is not None and 
                "gemini" in self.model_name and 
                self.get_thinking_budget() is not None) 