"""
Hybrid Coverage Analyzer Tester
Test the hybrid AI + Formula coverage analysis as a separate module
"""

import os
import json
import csv
import glob
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

@dataclass
class CoverageTestResult:
    """Results from coverage testing"""
    requirement_id: str
    requirement_title: str
    test_count: int
    formula_score: float
    ai_score: Optional[float]
    hybrid_score: float
    analysis_type: str
    confidence_level: str
    processing_time_ms: float

class HybridCoverageTester:
    """Test hybrid coverage analysis with real project data"""
    
    def __init__(self, ai_weight: float = 0.3, enable_ai: bool = True):
        self.ai_weight = ai_weight
        self.enable_ai = enable_ai and bool(os.getenv("OPENAI_API_KEY"))
        self.formula_weight = 1.0 - ai_weight
        
        print(f"Hybrid Coverage Tester Initialized:")
        print(f"  AI Mode: {'Enabled' if self.enable_ai else 'Disabled'}")
        print(f"  Formula Weight: {self.formula_weight * 100:.0f}%")
        print(f"  AI Weight: {self.ai_weight * 100:.0f}%" if self.enable_ai else "  AI Weight: N/A")
    
    def find_test_files(self, output_dir: str = "./output") -> List[Tuple[str, str]]:
        """Find existing test case and generation report files"""
        test_files = []
        
        # Look for test case JSON files
        json_pattern = os.path.join(output_dir, "test_cases_*.json")
        json_files = glob.glob(json_pattern)
        
        for json_file in json_files:
            # Find corresponding generation report
            basename = os.path.basename(json_file)
            # Extract timestamp and epic from filename
            parts = basename.replace("test_cases_", "").replace(".json", "")
            report_pattern = os.path.join(output_dir, f"generation_report_{parts}.json")
            report_files = glob.glob(report_pattern)
            
            if report_files:
                test_files.append((json_file, report_files[0]))
            else:
                test_files.append((json_file, None))
        
        return test_files
    
    def load_test_data(self, test_file: str, report_file: Optional[str] = None) -> Dict:
        """Load test case data and extract requirements"""
        with open(test_file, 'r', encoding='utf-8') as f:
            test_cases = json.load(f)
        
        # Load generation report if available
        report_data = {}
        if report_file and os.path.exists(report_file):
            with open(report_file, 'r', encoding='utf-8') as f:
                report_data = json.load(f)
        
        # Extract requirement information
        epic_key = report_data.get('epic_key', 'UNKNOWN')
        epic_title = report_data.get('epic_title', 'Unknown Epic')
        
        # Group test cases by source story
        requirements = {}
        for tc in test_cases:
            source_key = tc.get('source_jira_key', epic_key)
            if source_key not in requirements:
                requirements[source_key] = {
                    'id': source_key,
                    'title': f"Story: {source_key}",
                    'type': 'Story',
                    'acceptance_criteria': ['AC1: Basic functionality', 'AC2: Error handling', 'AC3: Edge cases'],
                    'test_cases': []
                }
            requirements[source_key]['test_cases'].append(tc)
        
        return {
            'epic': {
                'key': epic_key,
                'title': epic_title
            },
            'requirements': requirements,
            'report': report_data
        }
    
    def analyze_requirement_coverage(self, requirement: Dict, test_cases: List[Dict]) -> CoverageTestResult:
        """Analyze coverage for a single requirement using both methods"""
        start_time = datetime.now()
        
        # Formula-based analysis (always available)
        formula_score = self.calculate_formula_coverage(requirement, test_cases)
        
        # AI analysis (if enabled)
        ai_score = None
        if self.enable_ai:
            try:
                ai_score = self.simulate_ai_analysis(requirement, test_cases)
            except Exception as e:
                print(f"  Warning: AI analysis failed for {requirement['id']}: {e}")
        
        # Calculate hybrid score
        if ai_score is not None:
            hybrid_score = (formula_score * self.formula_weight) + (ai_score * self.ai_weight)
            analysis_type = "Hybrid"
            confidence = "High" if abs(formula_score - ai_score) < 15 else "Medium"
        else:
            hybrid_score = formula_score
            analysis_type = "Formula-Only"
            confidence = "Medium"
        
        processing_time = (datetime.now() - start_time).total_seconds() * 1000
        
        return CoverageTestResult(
            requirement_id=requirement['id'],
            requirement_title=requirement['title'],
            test_count=len(test_cases),
            formula_score=formula_score,
            ai_score=ai_score,
            hybrid_score=hybrid_score,
            analysis_type=analysis_type,
            confidence_level=confidence,
            processing_time_ms=processing_time
        )
    
    def calculate_formula_coverage(self, requirement: Dict, test_cases: List[Dict]) -> float:
        """Calculate coverage using formula-based method"""
        if not test_cases:
            return 0.0
        
        # 1. Mathematical coverage (test count vs acceptance criteria)
        total_tests = len(test_cases)
        expected_tests = max(2, len(requirement.get('acceptance_criteria', [])))
        math_coverage = min(100.0, (total_tests / expected_tests) * 100)
        
        # 2. Test type distribution coverage
        positive_tests = sum(1 for tc in test_cases if tc.get('test_type', '').lower() == 'positive')
        negative_tests = total_tests - positive_tests
        
        if total_tests > 0:
            pos_ratio = positive_tests / total_tests
            # Ideal: 60% positive, 40% negative
            deviation = abs(pos_ratio - 0.6)
            distribution_coverage = max(0, 100 - (deviation * 100))
        else:
            distribution_coverage = 0
        
        # 3. Test type diversity
        test_types = set()
        for tc in test_cases:
            title = tc.get('tc_title', '').lower()
            if any(word in title for word in ['error', 'invalid', 'fail']):
                test_types.add('error_handling')
            elif any(word in title for word in ['boundary', 'limit', 'edge']):
                test_types.add('boundary_testing')
            elif any(word in title for word in ['security', 'auth', 'permission']):
                test_types.add('security_testing')
            else:
                test_types.add('functional')
        
        diversity_coverage = min(100.0, (len(test_types) / 4) * 100)
        
        # Combine the three metrics
        formula_score = (math_coverage + distribution_coverage + diversity_coverage) / 3
        return round(formula_score, 1)
    
    def simulate_ai_analysis(self, requirement: Dict, test_cases: List[Dict]) -> float:
        """Simulate AI analysis (mock implementation for testing)"""
        # In real implementation, this would call OpenAI API
        # For testing, we'll simulate intelligent analysis
        
        base_score = 70.0  # Starting point
        
        # Simulate AI evaluating semantic quality
        quality_score = 0
        
        for tc in test_cases:
            title = tc.get('tc_title', '').lower()
            description = tc.get('tc_description', '').lower()
            steps = tc.get('test_steps', [])
            
            # Simulate AI understanding of test quality
            if any(word in title for word in ['verify', 'validate', 'ensure', 'confirm']):
                quality_score += 5  # Good test naming
            
            if len(description) > 50:
                quality_score += 3  # Detailed description
            
            if isinstance(steps, list) and len(steps) >= 3:
                quality_score += 4  # Proper step breakdown
            
            if any(word in title for word in ['edge', 'boundary', 'invalid', 'error']):
                quality_score += 6  # Edge case coverage
            
            # Simulate semantic understanding
            req_words = set(requirement['title'].lower().split())
            tc_words = set(title.split())
            semantic_match = len(req_words & tc_words) / max(len(req_words), 1)
            quality_score += semantic_match * 10
        
        # Simulate AI gap detection
        gap_penalty = 0
        test_titles = ' '.join([tc.get('tc_title', '') for tc in test_cases]).lower()
        
        # Check for common missing scenarios
        if 'login' in requirement['title'].lower() or 'auth' in requirement['title'].lower():
            if 'password' not in test_titles:
                gap_penalty += 5
            if 'invalid' not in test_titles:
                gap_penalty += 3
        
        final_score = min(100.0, base_score + quality_score - gap_penalty)
        return round(final_score, 1)
    
    def run_comprehensive_test(self, output_dir: str = "./output") -> Dict:
        """Run comprehensive test on all available test files"""
        print(f"Starting comprehensive hybrid coverage test...")
        print(f"Scanning directory: {output_dir}")
        
        test_files = self.find_test_files(output_dir)
        if not test_files:
            print(f"No test files found in {output_dir}")
            return {"error": "No test files found"}
        
        print(f"Found {len(test_files)} test file(s)")
        
        all_results = []
        summary_stats = {
            "total_requirements": 0,
            "total_test_cases": 0,
            "avg_formula_score": 0.0,
            "avg_ai_score": 0.0,
            "avg_hybrid_score": 0.0,
            "avg_processing_time": 0.0,
            "ai_success_rate": 0.0
        }
        
        for test_file, report_file in test_files:
            print(f"\nProcessing: {os.path.basename(test_file)}")
            
            try:
                test_data = self.load_test_data(test_file, report_file)
                
                for req_id, requirement in test_data['requirements'].items():
                    print(f"  Analyzing requirement: {req_id}")
                    
                    result = self.analyze_requirement_coverage(
                        requirement, 
                        requirement['test_cases']
                    )
                    all_results.append(result)
                    
                    print(f"    Formula: {result.formula_score}% | " +
                          f"AI: {result.ai_score}% | " if result.ai_score else "AI: N/A | " +
                          f"Hybrid: {result.hybrid_score}% | " +
                          f"Tests: {result.test_count} | " +
                          f"Time: {result.processing_time_ms:.0f}ms")
                
            except Exception as e:
                print(f"  Error processing {test_file}: {e}")
                continue
        
        # Calculate summary statistics
        if all_results:
            summary_stats["total_requirements"] = len(all_results)
            summary_stats["total_test_cases"] = sum(r.test_count for r in all_results)
            summary_stats["avg_formula_score"] = round(sum(r.formula_score for r in all_results) / len(all_results), 1)
            
            ai_results = [r for r in all_results if r.ai_score is not None]
            if ai_results:
                summary_stats["avg_ai_score"] = round(sum(r.ai_score for r in ai_results) / len(ai_results), 1)
                summary_stats["ai_success_rate"] = round((len(ai_results) / len(all_results)) * 100, 1)
            
            summary_stats["avg_hybrid_score"] = round(sum(r.hybrid_score for r in all_results) / len(all_results), 1)
            summary_stats["avg_processing_time"] = round(sum(r.processing_time_ms for r in all_results) / len(all_results), 1)
        
        # Save detailed results
        results_file = self.save_test_results(all_results, summary_stats)
        
        return {
            "results": all_results,
            "summary": summary_stats,
            "results_file": results_file
        }
    
    def save_test_results(self, results: List[CoverageTestResult], summary: Dict) -> str:
        """Save test results to file"""
        timestamp = datetime.now().strftime("%Y%m%dT%H%M%SZ")
        filename = f"hybrid_coverage_test_results_{timestamp}.json"
        filepath = os.path.join("./output", filename)
        
        output_data = {
            "test_timestamp": datetime.now().isoformat(),
            "configuration": {
                "ai_enabled": self.enable_ai,
                "ai_weight": self.ai_weight,
                "formula_weight": self.formula_weight
            },
            "summary": summary,
            "detailed_results": [asdict(result) for result in results]
        }
        
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"\nTest results saved to: {filepath}")
        return filepath
    
    def print_comparison_report(self, results: Dict):
        """Print a formatted comparison report"""
        if "error" in results:
            print(f"Error: {results['error']}")
            return
        
        summary = results['summary']
        
        print("\n" + "="*70)
        print("HYBRID vs FORMULA-BASED COVERAGE: TEST RESULTS")
        print("="*70)
        
        print(f"Configuration:")
        print(f"  AI Mode: {'Enabled' if self.enable_ai else 'Disabled'}")
        print(f"  Weighting: {self.formula_weight*100:.0f}% Formula + {self.ai_weight*100:.0f}% AI")
        
        print(f"\nTest Coverage:")
        print(f"  Requirements Analyzed: {summary['total_requirements']}")
        print(f"  Total Test Cases: {summary['total_test_cases']}")
        print(f"  Avg Tests per Requirement: {summary['total_test_cases']/max(summary['total_requirements'], 1):.1f}")
        
        print(f"\nScore Comparison:")
        print(f"  Average Formula Score: {summary['avg_formula_score']:.1f}%")
        if summary['avg_ai_score'] > 0:
            print(f"  Average AI Score: {summary['avg_ai_score']:.1f}%")
            print(f"  AI Success Rate: {summary['ai_success_rate']:.1f}%")
            
            score_diff = summary['avg_ai_score'] - summary['avg_formula_score']
            print(f"  AI vs Formula Difference: {score_diff:+.1f}%")
        else:
            print(f"  AI Analysis: Not Available")
        
        print(f"  Average Hybrid Score: {summary['avg_hybrid_score']:.1f}%")
        hybrid_diff = summary['avg_hybrid_score'] - summary['avg_formula_score']
        print(f"  Hybrid vs Formula Difference: {hybrid_diff:+.1f}%")
        
        print(f"\nPerformance:")
        print(f"  Average Processing Time: {summary['avg_processing_time']:.0f}ms per requirement")
        
        # Recommendations
        print(f"\nRecommendations:")
        if summary['avg_ai_score'] > 0:
            if abs(hybrid_diff) < 5:
                print(f"  ✓ Hybrid approach shows minimal difference - safe to deploy")
            elif hybrid_diff > 5:
                print(f"  ✓ Hybrid approach shows {hybrid_diff:.1f}% improvement - recommended")
            else:
                print(f"  ⚠ Formula approach more conservative by {abs(hybrid_diff):.1f}%")
        else:
            print(f"  ⚠ AI analysis not available - using formula-only mode")
        
        print(f"="*70)

def main():
    """Main test function"""
    print("Hybrid Coverage Analyzer - Standalone Tester")
    print("=" * 50)
    
    # Test different configurations
    configs_to_test = [
        {"ai_weight": 0.0, "enable_ai": False, "name": "Pure Formula"},
        {"ai_weight": 0.2, "enable_ai": True, "name": "Conservative Hybrid (20% AI)"},
        {"ai_weight": 0.3, "enable_ai": True, "name": "Balanced Hybrid (30% AI)"},
        {"ai_weight": 0.5, "enable_ai": True, "name": "Progressive Hybrid (50% AI)"}
    ]
    
    print(f"Testing {len(configs_to_test)} different configurations...")
    
    for i, config in enumerate(configs_to_test, 1):
        print(f"\n[{i}/{len(configs_to_test)}] Testing: {config['name']}")
        print("-" * 50)
        
        tester = HybridCoverageTester(
            ai_weight=config['ai_weight'], 
            enable_ai=config['enable_ai']
        )
        
        results = tester.run_comprehensive_test()
        tester.print_comparison_report(results)
        
        if i < len(configs_to_test):
            input("\nPress Enter to continue to next configuration...")

if __name__ == "__main__":
    main()