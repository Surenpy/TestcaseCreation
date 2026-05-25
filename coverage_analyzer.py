"""
Test Case Coverage and Traceability Matrix Generator
Generates comprehensive coverage reports and traceability matrices after test case generation
"""

import os
import json
import csv
import pandas as pd
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass, asdict
import matplotlib.pyplot as plt
import seaborn as sns
from dotenv import load_dotenv

load_dotenv()

@dataclass
class RequirementCoverage:
    """Coverage information for a single requirement"""
    requirement_id: str
    requirement_title: str
    requirement_type: str  # Epic, Story, Task, etc.
    priority: str
    acceptance_criteria_count: int
    test_cases_generated: int
    positive_test_cases: int
    negative_test_cases: int
    coverage_percentage: float
    test_types_covered: List[str]
    missing_coverage: List[str]

@dataclass
class TraceabilityLink:
    """Traceability link between requirement and test case"""
    requirement_id: str
    requirement_title: str
    test_case_id: str
    test_case_title: str
    test_type: str
    coverage_type: str  # AC_Coverage, Boundary_Testing, Error_Handling, etc.

@dataclass
class CoverageMetrics:
    """Overall coverage metrics"""
    total_requirements: int
    fully_covered_requirements: int
    partially_covered_requirements: int
    uncovered_requirements: int
    total_test_cases: int
    positive_test_cases: int
    negative_test_cases: int
    coverage_percentage: float
    average_tests_per_requirement: float

class TestCaseCoverageAnalyzer:
    """Analyze test case coverage and generate traceability matrices"""
    
    def __init__(self, output_dir: str = "./output"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
    
    def analyze_coverage_from_files(self, generation_report_file: str, test_cases_file: str) -> Dict:
        """Analyze coverage from generated report and test case files"""
        
        # Load generation report
        with open(generation_report_file, 'r', encoding='utf-8') as f:
            generation_report = json.load(f)
        
        # Load test cases
        test_cases = []
        if test_cases_file.endswith('.json'):
            with open(test_cases_file, 'r', encoding='utf-8') as f:
                test_cases = json.load(f)
        elif test_cases_file.endswith('.csv'):
            test_cases = self._load_test_cases_from_csv(test_cases_file)
        
        return self.analyze_coverage(generation_report, test_cases)
    
    def _load_test_cases_from_csv(self, csv_file: str) -> List[Dict]:
        """Load test cases from CSV file"""
        test_cases = []
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                test_case = {
                    "tc_id": f"TC_{row['jira_key'].replace('-', '_')}_{len(test_cases)+1:03d}",
                    "tc_title": row['title'],
                    "tc_description": row['description'],
                    "test_type": row['type'],
                    "source_jira_key": row['jira_key'],
                    "tags": row['tags'].split(',') if row['tags'] else []
                }
                test_cases.append(test_case)
        return test_cases
    
    def analyze_coverage(self, generation_report: Dict, test_cases: List[Dict]) -> Dict:
        """Perform comprehensive coverage analysis"""
        
        epic_key = generation_report.get('epic_key', 'Unknown')
        epic_title = generation_report.get('epic_title', 'Unknown Epic')
        
        # Extract requirements from the epic and user stories
        requirements = self._extract_requirements_from_report(generation_report)
        
        # Analyze coverage for each requirement
        requirement_coverages = []
        traceability_links = []
        
        for req in requirements:
            coverage = self._analyze_requirement_coverage(req, test_cases)
            requirement_coverages.append(coverage)
            
            # Generate traceability links
            req_test_cases = [tc for tc in test_cases if tc.get('source_jira_key') == req['id']]
            for tc in req_test_cases:
                link = TraceabilityLink(
                    requirement_id=req['id'],
                    requirement_title=req['title'],
                    test_case_id=tc.get('tc_id', ''),
                    test_case_title=tc.get('tc_title', ''),
                    test_type=tc.get('test_type', 'Unknown'),
                    coverage_type=self._determine_coverage_type(tc)
                )
                traceability_links.append(link)
        
        # Calculate overall metrics
        overall_metrics = self._calculate_overall_metrics(requirement_coverages, test_cases)
        
        # Generate coverage analysis results
        analysis_results = {
            "epic_info": {
                "epic_key": epic_key,
                "epic_title": epic_title,
                "analysis_timestamp": datetime.now().isoformat()
            },
            "coverage_metrics": asdict(overall_metrics),
            "requirement_coverage": [asdict(rc) for rc in requirement_coverages],
            "traceability_matrix": [asdict(tl) for tl in traceability_links],
            "coverage_gaps": self._identify_coverage_gaps(requirement_coverages),
            "recommendations": self._generate_coverage_recommendations(requirement_coverages, overall_metrics)
        }
        
        return analysis_results
    
    def _extract_requirements_from_report(self, generation_report: Dict) -> List[Dict]:
        """Extract requirements information from generation report"""
        requirements = []
        
        # Add epic as a requirement
        epic_req = {
            "id": generation_report.get('epic_key', 'Unknown'),
            "title": generation_report.get('epic_title', 'Unknown Epic'),
            "type": "Epic",
            "priority": "High",  # Assume epic is high priority
            "acceptance_criteria": []  # Would need to be extracted from epic details
        }
        requirements.append(epic_req)
        
        # Extract user stories from test cases (since we don't have direct user story data)
        user_stories = {}
        for tc in generation_report.get('test_cases', []):
            source_story = tc.get('source_story', '')
            if source_story and source_story not in user_stories:
                user_stories[source_story] = {
                    "id": source_story,
                    "title": f"User Story: {source_story}",
                    "type": "Story",
                    "priority": "Medium",  # Default priority
                    "acceptance_criteria": []  # Would need to be extracted
                }
        
        requirements.extend(user_stories.values())
        return requirements
    
    def _analyze_requirement_coverage(self, requirement: Dict, test_cases: List[Dict]) -> RequirementCoverage:
        """Analyze coverage for a single requirement"""
        req_id = requirement['id']
        req_test_cases = [tc for tc in test_cases if tc.get('source_jira_key') == req_id]
        
        positive_tests = len([tc for tc in req_test_cases if tc.get('test_type', '').lower() == 'positive'])
        negative_tests = len([tc for tc in req_test_cases if tc.get('test_type', '').lower() == 'negative'])
        
        # Determine test types covered
        test_types_covered = list(set([tc.get('test_type', 'Unknown') for tc in req_test_cases]))
        
        # Calculate coverage percentage (simplified)
        # This could be more sophisticated based on acceptance criteria mapping
        total_tests = len(req_test_cases)
        expected_min_tests = max(2, len(requirement.get('acceptance_criteria', [])))  # At least 2 tests per requirement
        coverage_percentage = min(100.0, (total_tests / expected_min_tests) * 100) if expected_min_tests > 0 else 0
        
        # Identify missing coverage types
        missing_coverage = []
        if positive_tests == 0:
            missing_coverage.append("Positive Test Cases")
        if negative_tests == 0:
            missing_coverage.append("Negative Test Cases")
        if total_tests < expected_min_tests:
            missing_coverage.append("Insufficient Test Coverage")
        
        return RequirementCoverage(
            requirement_id=req_id,
            requirement_title=requirement['title'],
            requirement_type=requirement['type'],
            priority=requirement['priority'],
            acceptance_criteria_count=len(requirement.get('acceptance_criteria', [])),
            test_cases_generated=total_tests,
            positive_test_cases=positive_tests,
            negative_test_cases=negative_tests,
            coverage_percentage=coverage_percentage,
            test_types_covered=test_types_covered,
            missing_coverage=missing_coverage
        )
    
    def _determine_coverage_type(self, test_case: Dict) -> str:
        """Determine what type of coverage this test case provides"""
        title = test_case.get('tc_title', '').lower()
        description = test_case.get('tc_description', '').lower()
        tags = test_case.get('tags', [])
        
        # Analyze based on title, description, and tags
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
    
    def _calculate_overall_metrics(self, requirement_coverages: List[RequirementCoverage], test_cases: List[Dict]) -> CoverageMetrics:
        """Calculate overall coverage metrics"""
        total_requirements = len(requirement_coverages)
        fully_covered = len([rc for rc in requirement_coverages if rc.coverage_percentage >= 90])
        partially_covered = len([rc for rc in requirement_coverages if 10 <= rc.coverage_percentage < 90])
        uncovered = len([rc for rc in requirement_coverages if rc.coverage_percentage < 10])
        
        total_test_cases = len(test_cases)
        positive_tests = len([tc for tc in test_cases if tc.get('test_type', '').lower() == 'positive'])
        negative_tests = len([tc for tc in test_cases if tc.get('test_type', '').lower() == 'negative'])
        
        overall_coverage = (sum([rc.coverage_percentage for rc in requirement_coverages]) / total_requirements) if total_requirements > 0 else 0
        avg_tests_per_req = total_test_cases / total_requirements if total_requirements > 0 else 0
        
        return CoverageMetrics(
            total_requirements=total_requirements,
            fully_covered_requirements=fully_covered,
            partially_covered_requirements=partially_covered,
            uncovered_requirements=uncovered,
            total_test_cases=total_test_cases,
            positive_test_cases=positive_tests,
            negative_test_cases=negative_tests,
            coverage_percentage=overall_coverage,
            average_tests_per_requirement=avg_tests_per_req
        )
    
    def _identify_coverage_gaps(self, requirement_coverages: List[RequirementCoverage]) -> Dict:
        """Identify coverage gaps and areas needing attention"""
        gaps = {
            "low_coverage_requirements": [],
            "missing_negative_tests": [],
            "missing_positive_tests": [],
            "single_test_requirements": []
        }
        
        for rc in requirement_coverages:
            if rc.coverage_percentage < 50:
                gaps["low_coverage_requirements"].append({
                    "requirement_id": rc.requirement_id,
                    "title": rc.requirement_title,
                    "coverage": rc.coverage_percentage
                })
            
            if rc.negative_test_cases == 0:
                gaps["missing_negative_tests"].append(rc.requirement_id)
            
            if rc.positive_test_cases == 0:
                gaps["missing_positive_tests"].append(rc.requirement_id)
            
            if rc.test_cases_generated == 1:
                gaps["single_test_requirements"].append(rc.requirement_id)
        
        return gaps
    
    def _generate_coverage_recommendations(self, requirement_coverages: List[RequirementCoverage], overall_metrics: CoverageMetrics) -> List[str]:
        """Generate recommendations based on coverage analysis"""
        recommendations = []
        
        if overall_metrics.coverage_percentage < 70:
            recommendations.append("Overall test coverage is below 70%. Consider adding more test cases.")
        
        if overall_metrics.uncovered_requirements > 0:
            recommendations.append(f"{overall_metrics.uncovered_requirements} requirements have minimal test coverage. Priority review needed.")
        
        if overall_metrics.negative_test_cases < overall_metrics.positive_test_cases * 0.3:
            recommendations.append("Consider adding more negative test cases for better error handling coverage.")
        
        single_test_reqs = [rc for rc in requirement_coverages if rc.test_cases_generated == 1]
        if single_test_reqs:
            recommendations.append(f"{len(single_test_reqs)} requirements have only one test case. Consider adding edge cases.")
        
        high_priority_low_coverage = [rc for rc in requirement_coverages if rc.priority == 'High' and rc.coverage_percentage < 80]
        if high_priority_low_coverage:
            recommendations.append(f"{len(high_priority_low_coverage)} high-priority requirements have insufficient coverage.")
        
        return recommendations
    
    def generate_coverage_reports(self, analysis_results: Dict, epic_key: str) -> Dict[str, str]:
        """Generate comprehensive coverage reports in multiple formats"""
        timestamp = datetime.now().strftime("%Y%m%dT%H%M%SZ")
        report_files = {}
        
        # 1. Generate detailed JSON report
        json_file = os.path.join(self.output_dir, f"coverage_analysis_{epic_key.replace('-', '_')}_{timestamp}.json")
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(analysis_results, f, indent=2, ensure_ascii=False)
        report_files['json'] = json_file
        
        # 2. Generate CSV traceability matrix
        csv_file = os.path.join(self.output_dir, f"traceability_matrix_{epic_key.replace('-', '_')}_{timestamp}.csv")
        self._generate_csv_traceability_matrix(analysis_results, csv_file)
        report_files['csv'] = csv_file
        
        # 3. Generate HTML coverage report
        html_file = os.path.join(self.output_dir, f"coverage_report_{epic_key.replace('-', '_')}_{timestamp}.html")
        self._generate_html_coverage_report(analysis_results, html_file)
        report_files['html'] = html_file
        
        # 4. Generate Excel workbook with multiple sheets
        excel_file = os.path.join(self.output_dir, f"coverage_workbook_{epic_key.replace('-', '_')}_{timestamp}.xlsx")
        self._generate_excel_workbook(analysis_results, excel_file)
        report_files['excel'] = excel_file
        
        return report_files
    
    def _generate_csv_traceability_matrix(self, analysis_results: Dict, csv_file: str):
        """Generate CSV traceability matrix"""
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            fieldnames = ['Requirement_ID', 'Requirement_Title', 'Test_Case_ID', 'Test_Case_Title', 
                         'Test_Type', 'Coverage_Type', 'Priority', 'Coverage_Percentage']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            
            # Create mapping of requirements to coverage
            req_coverage_map = {rc['requirement_id']: rc for rc in analysis_results['requirement_coverage']}
            
            for link in analysis_results['traceability_matrix']:
                req_coverage = req_coverage_map.get(link['requirement_id'], {})
                writer.writerow({
                    'Requirement_ID': link['requirement_id'],
                    'Requirement_Title': link['requirement_title'],
                    'Test_Case_ID': link['test_case_id'],
                    'Test_Case_Title': link['test_case_title'],
                    'Test_Type': link['test_type'],
                    'Coverage_Type': link['coverage_type'],
                    'Priority': req_coverage.get('priority', 'Unknown'),
                    'Coverage_Percentage': req_coverage.get('coverage_percentage', 0)
                })
    
    def _generate_html_coverage_report(self, analysis_results: Dict, html_file: str):
        """Generate HTML coverage report with visualizations"""
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Test Coverage Report - {analysis_results['epic_info']['epic_title']}</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                .header {{ background-color: #f0f0f0; padding: 20px; border-radius: 5px; }}
                .metrics {{ display: flex; justify-content: space-around; margin: 20px 0; }}
                .metric {{ text-align: center; background-color: #e8f4fd; padding: 15px; border-radius: 5px; }}
                .coverage-table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                .coverage-table th, .coverage-table td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                .coverage-table th {{ background-color: #4CAF50; color: white; }}
                .high-coverage {{ background-color: #d4edda; }}
                .medium-coverage {{ background-color: #fff3cd; }}
                .low-coverage {{ background-color: #f8d7da; }}
                .recommendations {{ background-color: #fff3cd; padding: 15px; border-radius: 5px; margin: 20px 0; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>Test Coverage Report</h1>
                <h2>{analysis_results['epic_info']['epic_title']} ({analysis_results['epic_info']['epic_key']})</h2>
                <p>Generated: {analysis_results['epic_info']['analysis_timestamp']}</p>
            </div>
            
            <div class="metrics">
                <div class="metric">
                    <h3>{analysis_results['coverage_metrics']['total_requirements']}</h3>
                    <p>Total Requirements</p>
                </div>
                <div class="metric">
                    <h3>{analysis_results['coverage_metrics']['total_test_cases']}</h3>
                    <p>Total Test Cases</p>
                </div>
                <div class="metric">
                    <h3>{analysis_results['coverage_metrics']['coverage_percentage']:.1f}%</h3>
                    <p>Overall Coverage</p>
                </div>
                <div class="metric">
                    <h3>{analysis_results['coverage_metrics']['average_tests_per_requirement']:.1f}</h3>
                    <p>Tests per Requirement</p>
                </div>
            </div>
            
            <h3>Requirements Coverage</h3>
            <table class="coverage-table">
                <tr>
                    <th>Requirement ID</th>
                    <th>Title</th>
                    <th>Type</th>
                    <th>Priority</th>
                    <th>Test Cases</th>
                    <th>Coverage %</th>
                    <th>Positive/Negative</th>
                    <th>Missing Coverage</th>
                </tr>
        """
        
        for req in analysis_results['requirement_coverage']:
            coverage_class = "high-coverage" if req['coverage_percentage'] >= 80 else "medium-coverage" if req['coverage_percentage'] >= 50 else "low-coverage"
            html_content += f"""
                <tr class="{coverage_class}">
                    <td>{req['requirement_id']}</td>
                    <td>{req['requirement_title']}</td>
                    <td>{req['requirement_type']}</td>
                    <td>{req['priority']}</td>
                    <td>{req['test_cases_generated']}</td>
                    <td>{req['coverage_percentage']:.1f}%</td>
                    <td>{req['positive_test_cases']}/{req['negative_test_cases']}</td>
                    <td>{', '.join(req['missing_coverage']) if req['missing_coverage'] else 'None'}</td>
                </tr>
            """
        
        html_content += """
            </table>
            
            <div class="recommendations">
                <h3>Recommendations</h3>
                <ul>
        """
        
        for rec in analysis_results['recommendations']:
            html_content += f"<li>{rec}</li>"
        
        html_content += """
                </ul>
            </div>
        </body>
        </html>
        """
        
        with open(html_file, 'w', encoding='utf-8') as f:
            f.write(html_content)
    
    def _generate_excel_workbook(self, analysis_results: Dict, excel_file: str):
        """Generate comprehensive Excel workbook with multiple sheets"""
        try:
            with pd.ExcelWriter(excel_file, engine='openpyxl') as writer:
                # Sheet 1: Coverage Summary
                summary_data = {
                    'Metric': ['Total Requirements', 'Total Test Cases', 'Overall Coverage %', 
                              'Fully Covered Requirements', 'Partially Covered Requirements', 
                              'Uncovered Requirements', 'Average Tests per Requirement'],
                    'Value': [
                        analysis_results['coverage_metrics']['total_requirements'],
                        analysis_results['coverage_metrics']['total_test_cases'],
                        f"{analysis_results['coverage_metrics']['coverage_percentage']:.1f}%",
                        analysis_results['coverage_metrics']['fully_covered_requirements'],
                        analysis_results['coverage_metrics']['partially_covered_requirements'],
                        analysis_results['coverage_metrics']['uncovered_requirements'],
                        f"{analysis_results['coverage_metrics']['average_tests_per_requirement']:.1f}"
                    ]
                }
                pd.DataFrame(summary_data).to_excel(writer, sheet_name='Coverage Summary', index=False)
                
                # Sheet 2: Requirements Coverage
                req_df = pd.DataFrame(analysis_results['requirement_coverage'])
                req_df.to_excel(writer, sheet_name='Requirements Coverage', index=False)
                
                # Sheet 3: Traceability Matrix
                trace_df = pd.DataFrame(analysis_results['traceability_matrix'])
                trace_df.to_excel(writer, sheet_name='Traceability Matrix', index=False)
                
                # Sheet 4: Coverage Gaps
                gaps_data = []
                for gap_type, items in analysis_results['coverage_gaps'].items():
                    if isinstance(items, list) and items:
                        for item in items:
                            if isinstance(item, dict):
                                gaps_data.append({
                                    'Gap Type': gap_type.replace('_', ' ').title(),
                                    'Requirement ID': item.get('requirement_id', str(item)),
                                    'Title': item.get('title', ''),
                                    'Coverage': item.get('coverage', '')
                                })
                            else:
                                gaps_data.append({
                                    'Gap Type': gap_type.replace('_', ' ').title(),
                                    'Requirement ID': str(item),
                                    'Title': '',
                                    'Coverage': ''
                                })
                
                if gaps_data:
                    pd.DataFrame(gaps_data).to_excel(writer, sheet_name='Coverage Gaps', index=False)
                
        except ImportError:
            print("Warning: openpyxl not available. Skipping Excel report generation.")
            print("Install with: pip install openpyxl")

# Integration function to be called from main script
def generate_coverage_analysis(generation_report_file: str, test_cases_file: str, epic_key: str) -> Dict[str, str]:
    """
    Main function to generate comprehensive coverage analysis and traceability matrix
    
    Args:
        generation_report_file: Path to generation report JSON
        test_cases_file: Path to test cases JSON or CSV
        epic_key: Epic key for naming reports
    
    Returns:
        Dict of generated report files
    """
    analyzer = TestCaseCoverageAnalyzer()
    
    print(f"🔍 Analyzing test coverage for epic {epic_key}...")
    
    # Perform coverage analysis
    analysis_results = analyzer.analyze_coverage_from_files(generation_report_file, test_cases_file)
    
    # Generate reports
    report_files = analyzer.generate_coverage_reports(analysis_results, epic_key)
    
    # Print summary
    metrics = analysis_results['coverage_metrics']
    print(f"📊 Coverage Analysis Complete:")
    print(f"   - Total Requirements: {metrics['total_requirements']}")
    print(f"   - Total Test Cases: {metrics['total_test_cases']}")
    print(f"   - Overall Coverage: {metrics['coverage_percentage']:.1f}%")
    print(f"   - Fully Covered: {metrics['fully_covered_requirements']}")
    print(f"   - Needs Attention: {metrics['uncovered_requirements'] + metrics['partially_covered_requirements']}")
    
    print(f"\n📁 Generated Reports:")
    for report_type, file_path in report_files.items():
        print(f"   - {report_type.upper()}: {file_path}")
    
    return report_files

# CLI interface
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 4:
        print("Usage: python coverage_analyzer.py <generation_report.json> <test_cases.json> <epic_key>")
        print("Example: python coverage_analyzer.py output/generation_report_SCRUM_2.json output/test_cases_SCRUM_2.json SCRUM-2")
        sys.exit(1)
    
    generation_report = sys.argv[1]
    test_cases_file = sys.argv[2]
    epic_key = sys.argv[3]
    
    if not os.path.exists(generation_report):
        print(f"Error: Generation report file not found: {generation_report}")
        sys.exit(1)
    
    if not os.path.exists(test_cases_file):
        print(f"Error: Test cases file not found: {test_cases_file}")
        sys.exit(1)
    
    try:
        report_files = generate_coverage_analysis(generation_report, test_cases_file, epic_key)
        print(f"\n✅ Coverage analysis complete! Check the generated reports in the output directory.")
    except Exception as e:
        print(f"❌ Error generating coverage analysis: {e}")
        sys.exit(1)