"""
Data Analysis Module for Grading Results

This module provides a clean interface for analyzing grading results
from the agentic grader system, including correlation calculations
and visualization capabilities.
"""

import json
from typing import Dict, List, Tuple, Optional, Any, Union
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
from scipy.stats import gaussian_kde
from pysondb import db


class GradingDataAnalyzer:
    """
    Analyzer for grading results with visualization and correlation capabilities.
    
    This class handles loading, preprocessing, and analyzing grading data
    from PysonDB storage, providing clean methods for correlation analysis
    and visualization.
    """
    
    # Define grading methods and their corresponding cache keys
    GRADING_METHODS = {
        'absolute': 'absolute_grade_no_tags',
        'stage5_plain': 'stage5_plain_no_tags',
        'stage5_difficulty': 'stage5_difficulty_based_no_tags',
        'stage5_approachability': 'stage5_approachability_based_no_tags',
        'stage3': 'stage3_grade_no_tags'
    }
    
    # Correctness mapping to numerical values
    CORRECTNESS_MAPPING = {
        'Correct': 6,
        'Almost Correct': 4,
        'Some Correct Information': 2,
        'Incorrect': 0
    }
    
    def __init__(self, db_path: str = "intermediate_results.json", model_filter: str = "gemini_pro"):
        """
        Initialize the analyzer with data source.
        
        Args:
            db_path: Path to the PysonDB database file
            model_filter: Model to filter results by (e.g., 'gemini_pro')
        """
        self.db_path = db_path
        self.model_filter = model_filter
        self.raw_data = None
        self.processed_data = None
        
        # Load and preprocess data
        self._load_data()
        self._preprocess_data()
    
    def _load_data(self) -> None:
        """Load data from PysonDB database."""
        try:
            database = db.getDb(self.db_path)
            self.raw_data = database.getAll()
            
            # Filter by model
            self.raw_data = [
                doc for doc in self.raw_data 
                if self.model_filter in doc.get("stage_cache", {})
            ]
            
            print(f"Loaded {len(self.raw_data)} records for model '{self.model_filter}'")
            
        except Exception as e:
            raise FileNotFoundError(f"Could not load data from {self.db_path}: {e}")
    
    def _preprocess_data(self) -> None:
        """Preprocess and clean the loaded data."""
        if not self.raw_data:
            raise ValueError("No data loaded. Please check your database file.")
        
        # Extract correctness results and clean them
        correctness_results = []
        for doc in self.raw_data:
            correctness = doc.get("problem_data", {}).get("metadata", {}).get("correctness", "")
            correctness_results.append(self._normalize_correctness(correctness))
        
        # Create structured data
        self.processed_data = {
            'correctness': correctness_results,
            'raw_docs': self.raw_data
        }
        
        # Extract grading scores for each method
        for method, cache_key in self.GRADING_METHODS.items():
            scores, valid_indices = self._extract_grading_scores(cache_key)
            self.processed_data[method] = {
                'scores': scores,
                'valid_indices': valid_indices,
                'correctness': [correctness_results[i] for i in valid_indices]
            }
    
    def _normalize_correctness(self, correctness: str) -> str:
        """Normalize correctness labels to standard format."""
        correctness = correctness.strip()
        
        # Handle variations of "Some Correct"
        if correctness in ["Some Correct (3/7)", "Some Correct (1/7)", "Some Correct ", "Some Correct"]:
            return "Some Correct Information"
        elif correctness == "Correct ":
            return "Correct"
        
        return correctness
    
    def _extract_grading_scores(self, cache_key: str) -> Tuple[List[float], List[int]]:
        """Extract grading scores for a specific method."""
        scores = []
        valid_indices = []
        
        for i, doc in enumerate(self.raw_data):
            stage_cache = doc.get("stage_cache", {}).get(self.model_filter, {})
            
            if cache_key in stage_cache:
                try:
                    score = stage_cache[cache_key]["result"]["overall_assessment"]["score"]
                    scores.append(float(score))
                    valid_indices.append(i)
                except (KeyError, ValueError, TypeError):
                    continue
        
        return scores, valid_indices
    
    def _correctness_to_numerical(self, correctness_list: List[str]) -> List[int]:
        """Convert correctness labels to numerical values."""
        return [self.CORRECTNESS_MAPPING.get(c, 0) for c in correctness_list]
    
    def calculate_correlation(
        self, 
        method: str, 
        correlation_type: str = 'pearson',
        convert_scores: bool = False
    ) -> Tuple[float, float]:
        """
        Calculate correlation between human grades and model scores.
        
        Args:
            method: Grading method to analyze
            correlation_type: 'pearson' or 'spearman'
            convert_scores: Whether to convert scores using the convert_scores function
            
        Returns:
            Tuple of (correlation_coefficient, p_value)
        """
        if method not in self.processed_data:
            raise ValueError(f"Method '{method}' not found. Available: {list(self.processed_data.keys())}")
        
        method_data = self.processed_data[method]
        
        # Get numerical correctness values
        numerical_correctness = self._correctness_to_numerical(method_data['correctness'])
        
        # Get model scores
        model_scores = method_data['scores']
        
        # Convert scores if requested
        if convert_scores:
            model_scores = [self._convert_scores(score) for score in model_scores]
        
        # Calculate correlation
        if correlation_type.lower() == 'pearson':
            result = stats.pearsonr(numerical_correctness, model_scores)
        elif correlation_type.lower() == 'spearman':
            result = stats.spearmanr(numerical_correctness, model_scores)
        else:
            raise ValueError("correlation_type must be 'pearson' or 'spearman'")
        
        return result.statistic, result.pvalue
    
    def _convert_scores(self, score: float) -> int:
        """Convert scores to binned values (as in original notebook)."""
        if score == 0:
            return 0
        elif score in [1, 2, 3]:
            return 2
        elif score in [4, 5]:
            return 4
        elif score in [6, 7]:
            return 6
        else:
            return int(score)
    
    def get_correlation_summary(self) -> pd.DataFrame:
        """Get a summary of correlations for all methods."""
        results = []
        
        for method in self.GRADING_METHODS.keys():
            if method in self.processed_data:
                try:
                    # Pearson correlation
                    r_pearson, p_pearson = self.calculate_correlation(method, 'pearson')
                    r_spearman, p_spearman = self.calculate_correlation(method, 'spearman')
                    
                    results.append({
                        'Method': method,
                        'Pearson_r': round(r_pearson, 4),
                        'Pearson_p': round(p_pearson, 4),
                        'Spearman_r': round(r_spearman, 4),
                        'Spearman_p': round(p_spearman, 4),
                        'Sample_size': len(self.processed_data[method]['scores'])
                    })
                except Exception as e:
                    print(f"Error calculating correlation for {method}: {e}")
        
        return pd.DataFrame(results)
    
    def plot_ridgeline_histogram(
        self, 
        method: str, 
        figsize: Tuple[int, int] = (10, 6),
        save_path: Optional[str] = None
    ) -> None:
        """
        Create a ridgeline histogram plot for a specific grading method.
        
        Args:
            method: Grading method to plot
            figsize: Figure size tuple
            save_path: Path to save the plot (optional)
        """
        if method not in self.processed_data:
            raise ValueError(f"Method '{method}' not found")
        
        method_data = self.processed_data[method]
        
        # Group data by correctness level
        data_by_correctness = {}
        numerical_correctness = self._correctness_to_numerical(method_data['correctness'])
        
        for correctness, score in zip(numerical_correctness, method_data['scores']):
            if correctness not in data_by_correctness:
                data_by_correctness[correctness] = []
            data_by_correctness[correctness].append(score)
        
        # Create plot
        sns.set(style="white", rc={"axes.facecolor": (0, 0, 0, 0)})
        sorted_items = sorted(data_by_correctness.items(), key=lambda x: x[0])
        pal = sns.color_palette("Set2", len(sorted_items))
        
        fig, ax = plt.subplots(figsize=figsize, dpi=300)
        
        # Fixed-width bins
        bin_edges = np.arange(-0.5, 8, 1)
        bin_centers = 0.5 * (bin_edges[1:] + bin_edges[:-1])
        
        for i, (correctness_level, scores) in enumerate(sorted_items):
            counts, _ = np.histogram(scores, bins=bin_edges, density=True)
            
            # Plot filled histogram with vertical offset
            ax.fill_between(
                bin_centers, counts + i, i,
                step='mid', alpha=0.7, color=pal[i]
            )
            ax.plot(
                bin_centers, counts + i,
                drawstyle='steps-mid', linewidth=1.5, color=pal[i]
            )
            
            # Add label
            ax.text(
                bin_centers[-1] + 0.25, i, f'Human Grade: {correctness_level}',
                fontsize=12, va='center'
            )
        
        # Formatting
        ax.set_xlabel('Model Score', fontsize=14)
        ax.set_ylabel('')
        ax.set_yticks([])
        ax.set_title(f'Score Distribution by Human Grade - {method.title()}', fontsize=16, weight='bold')
        ax.grid(axis='x', linestyle='--', alpha=0.5)
        
        plt.tight_layout()
        
        if save_path:
            fig.savefig(save_path, dpi=300, bbox_inches='tight', transparent=True)
        
        plt.show()
    
    def plot_correlation_comparison(
        self, 
        methods: Optional[List[str]] = None,
        figsize: Tuple[int, int] = (12, 8)
    ) -> None:
        """
        Create a comparison plot of correlations across methods.
        
        Args:
            methods: List of methods to compare (None for all)
            figsize: Figure size tuple
        """
        if methods is None:
            methods = list(self.GRADING_METHODS.keys())
        
        # Calculate correlations
        correlations = []
        method_names = []
        
        for method in methods:
            if method in self.processed_data:
                try:
                    r_pearson, _ = self.calculate_correlation(method, 'pearson')
                    r_spearman, _ = self.calculate_correlation(method, 'spearman')
                    
                    correlations.append([r_pearson, r_spearman])
                    method_names.append(method.replace('_', ' ').title())
                except Exception as e:
                    print(f"Skipping {method}: {e}")
        
        # Create plot
        fig, ax = plt.subplots(figsize=figsize)
        
        x = np.arange(len(method_names))
        width = 0.35
        
        correlations = np.array(correlations)
        
        ax.bar(x - width/2, correlations[:, 0], width, label='Pearson', alpha=0.8)
        ax.bar(x + width/2, correlations[:, 1], width, label='Spearman', alpha=0.8)
        
        ax.set_xlabel('Grading Method', fontsize=12)
        ax.set_ylabel('Correlation Coefficient', fontsize=12)
        ax.set_title('Correlation Comparison Across Grading Methods', fontsize=14, weight='bold')
        ax.set_xticks(x)
        ax.set_xticklabels(method_names, rotation=45, ha='right')
        ax.legend()
        ax.grid(axis='y', alpha=0.3)
        
        plt.tight_layout()
        plt.show()
    
    def get_method_statistics(self, method: str) -> Dict[str, Any]:
        """Get detailed statistics for a specific grading method."""
        if method not in self.processed_data:
            raise ValueError(f"Method '{method}' not found")
        
        method_data = self.processed_data[method]
        scores = method_data['scores']
        
        return {
            'method': method,
            'sample_size': len(scores),
            'mean_score': np.mean(scores),
            'std_score': np.std(scores),
            'min_score': np.min(scores),
            'max_score': np.max(scores),
            'median_score': np.median(scores),
            'score_distribution': np.histogram(scores, bins=8, range=(0, 7))[0].tolist()
        }
    
    def export_results(self, output_path: str) -> None:
        """Export analysis results to a JSON file."""
        results = {
            'correlation_summary': self.get_correlation_summary().to_dict('records'),
            'method_statistics': {},
            'metadata': {
                'total_samples': len(self.raw_data),
                'model_filter': self.model_filter,
                'grading_methods': list(self.GRADING_METHODS.keys())
            }
        }
        
        # Add method statistics
        for method in self.GRADING_METHODS.keys():
            if method in self.processed_data:
                results['method_statistics'][method] = self.get_method_statistics(method)
        
        with open(output_path, 'w') as f:
            json.dump(results, f, indent=2)
        
        print(f"Results exported to {output_path}") 