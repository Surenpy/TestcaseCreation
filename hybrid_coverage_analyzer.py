"""
Enhanced Coverage Analyzer with AI-Powered Quality Assessment
Combines rule-based coverage metrics with AI-powered quality analysis
"""

import os
import json
import requests
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from dotenv import load_dotenv

load_dotenv()

@dataclass
class AIQualityMetrics:
    """AI-assessed quality metrics for coverage"""
    semantic_coverage_score: float  # 0-100: How well tests cover requirement semantics
    requirement_complexity_score: float  # 0-100: AI assessment of requirement complexity
    test_quality_score: float  # 0-100: Quality of generated test cases
    missing_scenarios: List[str]  # AI-identified missing test scenarios
    edge_case_coverage: float  # 0-100: How well edge cases are covered
    risk_coverage_assessment: str  # Low/Medium/High risk areas covered
    ai_confidence: float  # 0-100: AI's confidence in its assessment

@dataclass
class HybridCoverageMetrics:
    """Combined rule-based and AI-enhanced coverage metrics"""
    # Rule-based metrics (reliable, auditable)
    mathematical_coverage: float
    test_count_coverage: float
    type_distribution_score: float
    
    # AI-enhanced metrics (intelligent, contextual)
    ai_quality_metrics: Optional[AIQualityMetrics]
    
    # Combined score
    hybrid_coverage_score: float
    confidence_level: str  # High/Medium/Low based on AI availability and agreement

class HybridCoverageAnalyzer:
    """Enhanced coverage analyzer with both rule-based and AI analysis"""
    
    def __init__(self, enable_ai: bool = True, ai_weight: float = 0.3):
        self.enable_ai = enable_ai and bool(os.getenv("OPENAI_API_KEY"))
        self.ai_weight = ai_weight  # How much weight to give AI vs formula (0.0-1.0)
        self.formula_weight = 1.0 - ai_weight
        
        print(f"🔧 Coverage Analysis Mode:")
        print(f"   - Formula-based: {self.formula_weight * 100:.0f}% weight")
        print(f"   - AI-enhanced: {self.ai_weight * 100:.0f}% weight" if self.enable_ai else "   - AI-enhanced: Disabled")
    
    def analyze_requirement_coverage_hybrid(self, requirement: Dict, test_cases: List[Dict]) -> HybridCoverageMetrics:
        """Analyze coverage using both rule-based and AI methods"""
        
        # 1. Calculate rule-based metrics (always available)
        math_coverage = self._calculate_mathematical_coverage(requirement, test_cases)
        count_coverage = self._calculate_test_count_coverage(requirement, test_cases)
        type_coverage = self._calculate_type_distribution_coverage(test_cases)
        
        # 2. Calculate AI metrics (if enabled and available)
        ai_metrics = None
        if self.enable_ai:
            try:
                ai_metrics = self._analyze_with_ai(requirement, test_cases)
            except Exception as e:
                print(f"⚠️  AI analysis failed for {requirement.get('id', 'Unknown')}: {e}")
        
        # 3. Combine into hybrid score
        hybrid_score, confidence = self._calculate_hybrid_score(
            math_coverage, count_coverage, type_coverage, ai_metrics
        )
        
        return HybridCoverageMetrics(
            mathematical_coverage=math_coverage,
            test_count_coverage=count_coverage,
            type_distribution_score=type_coverage,
            ai_quality_metrics=ai_metrics,
            hybrid_coverage_score=hybrid_score,
            confidence_level=confidence
        )
    
    def _calculate_mathematical_coverage(self, requirement: Dict, test_cases: List[Dict]) -> float:
        """Rule-based coverage calculation (current method)"""
        total_tests = len(test_cases)
        expected_min_tests = max(2, len(requirement.get('acceptance_criteria', [])))
        return min(100.0, (total_tests / expected_min_tests) * 100) if expected_min_tests > 0 else 0
    
    def _calculate_test_count_coverage(self, requirement: Dict, test_cases: List[Dict]) -> float:
        """Coverage based on test count distribution"""
        positive_tests = len([tc for tc in test_cases if tc.get('test_type', '').lower() == 'positive'])
        negative_tests = len([tc for tc in test_cases if tc.get('test_type', '').lower() == 'negative'])
        
        # Ideal ratio: 60% positive, 40% negative
        if len(test_cases) == 0:
            return 0
        
        pos_ratio = positive_tests / len(test_cases)
        neg_ratio = negative_tests / len(test_cases)
        
        # Calculate how close we are to ideal distribution
        pos_score = max(0, 100 - abs(pos_ratio - 0.6) * 100)
        neg_score = max(0, 100 - abs(neg_ratio - 0.4) * 100)
        
        return (pos_score + neg_score) / 2
    
    def _calculate_type_distribution_coverage(self, test_cases: List[Dict]) -> float:
        """Coverage based on test type diversity"""
        if not test_cases:
            return 0
        
        # Count different coverage types
        coverage_types = set()
        for tc in test_cases:
            tc_type = self._classify_test_type(tc)
            coverage_types.add(tc_type)
        
        # Ideal: At least 4 different types (Happy_Path, Error_Handling, Boundary_Testing, Security_Testing)
        ideal_types = 4
        actual_types = len(coverage_types)
        
        return min(100.0, (actual_types / ideal_types) * 100)
    
    def _classify_test_type(self, test_case: Dict) -> str:
        """Classify test case type (same as current method)"""
        title = test_case.get('tc_title', '').lower()
        
        if any(word in title for word in ['error', 'invalid', 'fail', 'exception']):
            return "Error_Handling"
        elif any(word in title for word in ['boundary', 'limit', 'edge', 'max', 'min']):
            return "Boundary_Testing"
        elif any(word in title for word in ['security', 'auth', 'permission', 'access']):
            return "Security_Testing"
        elif any(word in title for word in ['performance', 'load', 'speed', 'time']):
            return "Performance_Testing"
        elif test_case.get('test_type', '').lower() == 'positive':
            return "Happy_Path"
        else:
            return "Functional_Testing"
    
    def _analyze_with_ai(self, requirement: Dict, test_cases: List[Dict]) -> AIQualityMetrics:
        """Use AI to analyze coverage quality and completeness"""
        
        # Prepare prompt for AI analysis
        prompt = self._create_ai_coverage_prompt(requirement, test_cases)
        
        # Call OpenAI API
        ai_response = self._call_openai_for_coverage(prompt)
        
        # Parse AI response into metrics
        return self._parse_ai_coverage_response(ai_response)
    
    def _create_ai_coverage_prompt(self, requirement: Dict, test_cases: List[Dict]) -> str:
        """Create a structured prompt for AI coverage analysis"""
        
        test_summaries = []
        for tc in test_cases:
            test_summaries.append({
                "title": tc.get('tc_title', 'Unknown'),
                "type": tc.get('test_type', 'Unknown'),
                "steps": tc.get('test_steps', [])[:2] if isinstance(tc.get('test_steps'), list) else []  # First 2 steps
            })
        
        prompt = f"""You are a QA expert analyzing test coverage quality. Analyze how well the generated test cases cover the given requirement.

REQUIREMENT:
ID: {requirement.get('id', 'Unknown')}
Title: {requirement.get('title', 'Unknown')}
Type: {requirement.get('type', 'Unknown')}
Acceptance Criteria: {requirement.get('acceptance_criteria', [])}

GENERATED TEST CASES ({len(test_cases)} total):
{json.dumps(test_summaries, indent=2)}

ANALYSIS REQUIRED:
Provide a JSON response with these exact fields:

{{
  "semantic_coverage_score": <0-100>,
  "requirement_complexity_score": <0-100>,
  "test_quality_score": <0-100>,
  "missing_scenarios": ["scenario1", "scenario2"],
  "edge_case_coverage": <0-100>,
  "risk_coverage_assessment": "Low|Medium|High",
  "ai_confidence": <0-100>,
  "explanation": "Brief explanation of the analysis"
}}

SCORING CRITERIA:
- semantic_coverage_score: How well tests semantically match the requirement (0-100)
- requirement_complexity_score: Complexity of the requirement itself (0-100)
- test_quality_score: Overall quality and comprehensiveness of test cases (0-100)
- missing_scenarios: List of important scenarios not covered by existing tests
- edge_case_coverage: How well edge cases and boundary conditions are covered (0-100)
- risk_coverage_assessment: Overall risk level of coverage gaps
- ai_confidence: Your confidence in this analysis (0-100)

Respond with valid JSON only."""

        return prompt
    
    def _call_openai_for_coverage(self, prompt: str) -> Dict:
        """Call OpenAI API for coverage analysis"""
        
        headers = {
            "Authorization": f"Bearer {os.getenv('OPENAI_API_KEY')}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [
                {
                    "role": "system",
                    "content": "You are a QA expert analyzing test coverage. Always respond with valid JSON."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.2,  # Low temperature for consistent analysis
            "max_tokens": 1000
        }
        
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers=headers,
            json=payload,
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            content = result['choices'][0]['message']['content'].strip()
            
            # Clean up JSON response
            if content.startswith('```json'):
                content = content[7:-3]
            elif content.startswith('```'):
                content = content[3:-3]
            
            return json.loads(content)
        else:
            raise Exception(f"OpenAI API error: {response.status_code} - {response.text}")
    
    def _parse_ai_coverage_response(self, ai_response: Dict) -> AIQualityMetrics:
        """Parse AI response into structured metrics"""
        
        return AIQualityMetrics(
            semantic_coverage_score=ai_response.get('semantic_coverage_score', 0),
            requirement_complexity_score=ai_response.get('requirement_complexity_score', 50),
            test_quality_score=ai_response.get('test_quality_score', 0),
            missing_scenarios=ai_response.get('missing_scenarios', []),
            edge_case_coverage=ai_response.get('edge_case_coverage', 0),
            risk_coverage_assessment=ai_response.get('risk_coverage_assessment', 'Unknown'),
            ai_confidence=ai_response.get('ai_confidence', 0)
        )
    
    def _calculate_hybrid_score(self, math_coverage: float, count_coverage: float, 
                               type_coverage: float, ai_metrics: Optional[AIQualityMetrics]) -> Tuple[float, str]:
        """Combine rule-based and AI metrics into hybrid score"""
        
        # Calculate rule-based composite score
        rule_based_score = (math_coverage + count_coverage + type_coverage) / 3
        
        if not ai_metrics or not self.enable_ai:
            # Pure rule-based mode
            return rule_based_score, "Medium" if rule_based_score > 70 else "Low"
        
        # Calculate AI composite score
        ai_composite = (
            ai_metrics.semantic_coverage_score * 0.4 +
            ai_metrics.test_quality_score * 0.3 +
            ai_metrics.edge_case_coverage * 0.3
        )
        
        # Weight the scores
        hybrid_score = (rule_based_score * self.formula_weight) + (ai_composite * self.ai_weight)
        
        # Determine confidence level
        if ai_metrics.ai_confidence > 80 and abs(rule_based_score - ai_composite) < 20:
            confidence = "High"  # AI and rules agree
        elif ai_metrics.ai_confidence > 60:
            confidence = "Medium"  # Moderate AI confidence
        else:
            confidence = "Low"  # Low AI confidence or disagreement
        
        return hybrid_score, confidence

# Example usage and comparison function
def demonstrate_hybrid_vs_formula():
    """Demonstrate the difference between hybrid and pure formula approaches"""
    
    # Sample requirement and test cases for comparison
    sample_requirement = {
        "id": "DEMO-1",
        "title": "User Login Functionality",
        "type": "Story",
        "acceptance_criteria": [
            "User can login with valid credentials",
            "System shows error for invalid credentials", 
            "User session expires after timeout"
        ]
    }
    
    sample_test_cases = [
        {"tc_title": "Verify successful login with valid credentials", "test_type": "Positive"},
        {"tc_title": "Verify error message for invalid password", "test_type": "Negative"},
        {"tc_title": "Verify session timeout functionality", "test_type": "Positive"},
        {"tc_title": "Verify SQL injection protection in login", "test_type": "Negative"},
    ]
    
    print("=" * 60)
    print("HYBRID vs FORMULA COVERAGE COMPARISON")
    print("=" * 60)
    
    # Formula-based analysis (current)
    analyzer_formula = HybridCoverageAnalyzer(enable_ai=False)
    formula_result = analyzer_formula.analyze_requirement_coverage_hybrid(sample_requirement, sample_test_cases)
    
    print(f"\n📊 FORMULA-BASED COVERAGE:")
    print(f"   Mathematical Coverage: {formula_result.mathematical_coverage:.1f}%")
    print(f"   Test Count Coverage: {formula_result.test_count_coverage:.1f}%") 
    print(f"   Type Distribution: {formula_result.type_distribution_score:.1f}%")
    print(f"   Final Score: {formula_result.hybrid_coverage_score:.1f}%")
    print(f"   Confidence: {formula_result.confidence_level}")
    
    # Hybrid analysis (with AI)
    analyzer_hybrid = HybridCoverageAnalyzer(enable_ai=True, ai_weight=0.4)
    
    try:
        hybrid_result = analyzer_hybrid.analyze_requirement_coverage_hybrid(sample_requirement, sample_test_cases)
        
        print(f"\n🤖 HYBRID COVERAGE (Formula + AI):")
        print(f"   Mathematical Coverage: {hybrid_result.mathematical_coverage:.1f}%")
        print(f"   Test Count Coverage: {hybrid_result.test_count_coverage:.1f}%")
        print(f"   Type Distribution: {hybrid_result.type_distribution_score:.1f}%")
        
        if hybrid_result.ai_quality_metrics:
            ai = hybrid_result.ai_quality_metrics
            print(f"   AI Semantic Coverage: {ai.semantic_coverage_score:.1f}%")
            print(f"   AI Test Quality: {ai.test_quality_score:.1f}%")
            print(f"   AI Edge Case Coverage: {ai.edge_case_coverage:.1f}%")
            print(f"   Missing Scenarios: {', '.join(ai.missing_scenarios) if ai.missing_scenarios else 'None identified'}")
            print(f"   Risk Assessment: {ai.risk_coverage_assessment}")
            
        print(f"   Final Hybrid Score: {hybrid_result.hybrid_coverage_score:.1f}%")
        print(f"   Confidence: {hybrid_result.confidence_level}")
        
    except Exception as e:
        print(f"\n🤖 HYBRID COVERAGE: Not available ({e})")

if __name__ == "__main__":
    demonstrate_hybrid_vs_formula()