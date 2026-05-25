"""
Quick Test Script for Hybrid Coverage Analysis
Run this to immediately test the hybrid approach with your existing data
"""

import os
import sys
from hybrid_coverage_tester import HybridCoverageTester

def quick_test():
    """Run a quick test of the hybrid coverage analyzer"""
    
    print("🧪 HYBRID COVERAGE ANALYZER - QUICK TEST")
    print("=" * 50)
    
    # Check if we have test data
    output_dir = "./output"
    if not os.path.exists(output_dir):
        print(f"❌ Output directory not found: {output_dir}")
        print("   Please run the main test case generator first to create test data")
        return
    
    # Test with conservative hybrid approach (70% Formula + 30% AI)
    print("Testing Hybrid Approach: 70% Formula + 30% AI")
    print("-" * 50)
    
    tester = HybridCoverageTester(ai_weight=0.3, enable_ai=True)
    
    try:
        results = tester.run_comprehensive_test(output_dir)
        tester.print_comparison_report(results)
        
        if "results" in results and results["results"]:
            print(f"\n🎉 SUCCESS! Analyzed {len(results['results'])} requirements")
            print(f"📁 Detailed results saved to: {results.get('results_file', 'output/')}")
            
            # Show individual results
            print(f"\n📊 INDIVIDUAL REQUIREMENT RESULTS:")
            print("-" * 70)
            print(f"{'Requirement':<15} {'Tests':<6} {'Formula':<8} {'AI':<8} {'Hybrid':<8} {'Type':<12}")
            print("-" * 70)
            
            for result in results["results"][:10]:  # Show first 10
                ai_str = f"{result.ai_score:.1f}%" if result.ai_score else "N/A"
                print(f"{result.requirement_id:<15} {result.test_count:<6} " +
                      f"{result.formula_score:.1f}%{'':<3} {ai_str:<8} " +
                      f"{result.hybrid_score:.1f}%{'':<3} {result.analysis_type:<12}")
            
            if len(results["results"]) > 10:
                print(f"... and {len(results['results']) - 10} more requirements")
        else:
            print("⚠️  No results generated. Check if test data files exist in output/ directory")
            
    except Exception as e:
        print(f"❌ Error during testing: {e}")
        print(f"   Make sure you have test case files in the {output_dir} directory")

def show_comparison():
    """Show a side-by-side comparison"""
    print(f"\n🔍 FORMULA vs AI vs HYBRID: WHAT'S THE DIFFERENCE?")
    print("=" * 70)
    
    print(f"📏 FORMULA-BASED (Current):")
    print(f"   - Counts test cases vs acceptance criteria")
    print(f"   - Checks positive/negative test distribution") 
    print(f"   - Measures test type diversity")
    print(f"   - PROS: Fast, reliable, auditable, $0 cost")
    print(f"   - CONS: Surface-level, no semantic understanding")
    
    print(f"\n🤖 AI-ENHANCED:")
    print(f"   - Analyzes semantic match between tests and requirements")
    print(f"   - Evaluates test quality and completeness")
    print(f"   - Identifies missing scenarios and edge cases")
    print(f"   - PROS: Smart gap detection, quality assessment")
    print(f"   - CONS: Costs ~$0.02/analysis, non-deterministic")
    
    print(f"\n⚖️  HYBRID APPROACH:")
    print(f"   - Combines formula reliability with AI intelligence")
    print(f"   - Configurable weighting (e.g., 70% Formula + 30% AI)")
    print(f"   - Falls back to formula-only if AI unavailable")
    print(f"   - PROS: Best of both worlds, audit-friendly")
    print(f"   - CONS: Slight additional cost, requires tuning")

if __name__ == "__main__":
    show_comparison()
    print(f"\n" + "="*70)
    
    response = input(f"Run quick test on your existing data? (y/n): ").strip().lower()
    if response in ['y', 'yes']:
        quick_test()
    else:
        print(f"📖 To run later: python hybrid_coverage_tester.py")
        print(f"📖 Or: python quick_test_hybrid.py")