#!/bin/bash
# ===================================
# A-Share/HK/US Stock Smart Analysis System - Test Script
# ===================================
#
# Usage:
#   ./test.sh [test scenario]
#
# Test scenarios:
#   market      - Market review only
#   a-stock     - A-share individual stock analysis (Moutai, Ping An Bank)
#   etf         - ETF analysis (Satellite ETF 563230)
#   hk-stock    - HK stock analysis (Tencent, Alibaba)
#   us-stock    - US stock analysis (Apple, Tesla)
#   mixed       - Mixed market analysis
#   single      - Single stock mode test
#   dry-run     - Fetch data only, no analysis
#   full        - Full workflow test
#   quick       - Quick test (single stock)
#   all         - Run all tests
#
# Examples:
#   ./test.sh market      # Test market review
#   ./test.sh us-stock    # Test US stock analysis
#   ./test.sh quick       # Quick test
#

set -e

# Color definitions
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Print colored messages
info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

header() {
    echo ""
    echo "=============================================="
    echo -e "${GREEN}$1${NC}"
    echo "=============================================="
    echo ""
}

# Check Python environment
check_python() {
    if ! command -v python3 &> /dev/null; then
        error "Python3 is not installed"
        exit 1
    fi
    info "Python version: $(python3 --version)"
}

# Check dependencies
check_deps() {
    info "Checking dependencies..."
    python3 -c "import yfinance" 2>/dev/null || { warn "yfinance not installed, US stock tests may fail"; }
    python3 -c "import akshare" 2>/dev/null || { warn "akshare not installed, A-share/HK stock tests may fail"; }
    success "Dependency check complete"
}

# ==================== Test Scenarios ====================

# Test 1: Market review
test_market() {
    header "Test Scenario: Market Review"
    info "Running market review analysis..."
    python3 main.py --market-review "$@"
    success "Market review test complete"
}

# Test 2: A-share analysis
test_a_stock() {
    header "Test Scenario: A-Share Analysis"
    info "Analyzing A-shares: 600519(Moutai), 000001(Ping An Bank)"
    python3 main.py --stocks 600519,000001  --no-market-review "$@"
    success "A-share analysis test complete"
}

# Test 2.5: ETF analysis
test_etf() {
    header "Test Scenario: ETF Analysis"
    info "Analyzing ETF: 563230(Satellite ETF)"
    python3 main.py --stocks 563230,512400 --no-market-review "$@"
    success "ETF analysis test complete"
}

# Test 3: HK stock analysis
test_hk_stock() {
    header "Test Scenario: HK Stock Analysis"
    info "Analyzing HK stocks: hk00700(Tencent), hk09988(Alibaba)"
    python3 main.py --stocks hk00700,hk09988 --no-market-review "$@"
    success "HK stock analysis test complete"
}

# Test 4: US stock analysis
test_us_stock() {
    header "Test Scenario: US Stock Analysis"
    info "Analyzing US stocks: AAPL(Apple), TSLA(Tesla)"
    # Allow passthrough params, default without --no-notify
    python3 main.py --stocks AAPL --no-market-review "$@"
    success "US stock analysis test complete"
}

# Test 5: Mixed market
test_mixed() {
    header "Test Scenario: Mixed Market Analysis"
    info "Analyzing mixed markets: 600519(A-share), hk00700(HK stock), AAPL(US stock)"
    python3 main.py --stocks 600519,hk00700,AAPL --no-market-review
    success "Mixed market test complete"
}

# Test 6: Single stock push mode
test_single() {
    header "Test Scenario: Single Stock Push Mode"
    info "Testing single stock push mode..."
    python3 main.py --stocks 600519 --single-notify --no-market-review
    success "Single stock push mode test complete"
}

# Test 7: Dry-run mode
test_dry_run() {
    header "Test Scenario: Dry-Run Mode"
    info "Fetching data only, no AI analysis..."
    python3 main.py --stocks 600519,AAPL --dry-run --no-notify
    success "Dry-Run test complete"
}

# Test 8: Full workflow
test_full() {
    header "Test Scenario: Full Workflow"
    info "Running full analysis workflow (individual stocks + market review)..."
    python3 main.py --stocks 600519 --no-notify
    success "Full workflow test complete"
}

# Test 9: Quick test
test_quick() {
    header "Test Scenario: Quick Test"
    info "Single stock quick test..."
    python3 main.py --stocks 600519 --no-market-review
    success "Quick test complete"
}

# Test 10: Code recognition test
test_code_recognition() {
    header "Test Scenario: Code Recognition"
    info "Testing stock code recognition logic..."

    python3 << 'PYTEST'
import sys
sys.path.insert(0, '.')
from data_provider.akshare_fetcher import _is_hk_code, _is_us_code

test_cases = [
    # (code, expected_HK, expected_US, description)
    ("AAPL", False, True, "US-Apple"),
    ("TSLA", False, True, "US-Tesla"),
    ("BRK.B", False, True, "US-Berkshire B"),
    ("hk00700", True, False, "HK-Tencent"),
    ("HK09988", True, False, "HK-Alibaba"),
    ("600519", False, False, "A-share-Moutai"),
    ("000001", False, False, "A-share-Ping An"),
]

print("\nStock code recognition test:")
print("-" * 60)
all_pass = True
for code, exp_hk, exp_us, desc in test_cases:
    is_hk = _is_hk_code(code)
    is_us = _is_us_code(code)
    hk_ok = is_hk == exp_hk
    us_ok = is_us == exp_us
    status = "PASS" if (hk_ok and us_ok) else "FAIL"
    all_pass = all_pass and hk_ok and us_ok
    print(f"{status} {code:10} | HK:{is_hk:5} US:{is_us:5} | {desc}")

print("-" * 60)
print(f"{'All tests passed!' if all_pass else 'Some tests failed!'}")
sys.exit(0 if all_pass else 1)
PYTEST

    success "Code recognition test complete"
}

# Test 11: YFinance code conversion test
test_yfinance_convert() {
    header "Test Scenario: YFinance Code Conversion"
    info "Testing YFinance code conversion logic..."

    python3 << 'PYTEST'
import sys
sys.path.insert(0, '.')
from data_provider.yfinance_fetcher import YfinanceFetcher

fetcher = YfinanceFetcher()

test_cases = [
    ("AAPL", "AAPL", "US stock"),
    ("tsla", "TSLA", "US stock lowercase"),
    ("BRK.B", "BRK.B", "US stock special"),
    ("hk00700", "0700.HK", "HK stock"),
    ("HK09988", "9988.HK", "HK stock uppercase"),
    ("600519", "600519.SS", "A-share Shanghai"),
    ("000001", "000001.SZ", "A-share Shenzhen"),
    ("300750", "300750.SZ", "A-share ChiNext"),
]

print("\nYFinance code conversion test:")
print("-" * 60)
all_pass = True
for input_code, expected, desc in test_cases:
    result = fetcher._convert_stock_code(input_code)
    status = "PASS" if result == expected else "FAIL"
    all_pass = all_pass and (result == expected)
    print(f"{status} {input_code:10} -> {result:12} (expected: {expected:12}) | {desc}")

print("-" * 60)
print(f"{'All tests passed!' if all_pass else 'Some tests failed!'}")
sys.exit(0 if all_pass else 1)
PYTEST

    success "YFinance code conversion test complete"
}

# Test 12: Syntax check
test_syntax() {
    header "Test Scenario: Python Syntax Check"
    info "Checking all Python file syntax..."

    python3 -m py_compile main.py src/config.py src/notification.py \
        data_provider/akshare_fetcher.py \
        data_provider/yfinance_fetcher.py \
        bot/commands/analyze.py

    success "Syntax check passed"
}

# Test 13: Flake8 static analysis
test_flake8() {
    header "Test Scenario: Flake8 Static Analysis"
    info "Running Flake8 to check for critical errors..."

    if command -v flake8 &> /dev/null; then
        flake8 main.py src/config.py src/notification.py --select=F821,E999 --max-line-length=120
        success "Flake8 check passed"
    else
        warn "Flake8 not installed, skipping check"
    fi
}

# Run all tests
test_all() {
    header "Running All Tests"

    test_syntax
    test_code_recognition
    test_yfinance_convert
    test_flake8

    echo ""
    info "The following tests require network and API configuration, and may fail:"
    echo ""

    test_dry_run || warn "Dry-Run test failed (possibly network issue)"
    test_quick || warn "Quick test failed (possibly API issue)"

    success "All tests complete!"
}

# ==================== Main Program ====================

main() {
    header "A-Share/HK/US Stock Smart Analysis System - Tests"

    check_python
    check_deps

    case "${1:-help}" in
        market)
            shift
            test_market "$@"
            ;;
        a-stock|a_stock|astock)
            shift
            test_a_stock "$@"
            ;;
        etf)
            shift
            test_etf "$@"
            ;;
        hk-stock|hk_stock|hkstock|hk)
            shift
            test_hk_stock "$@"
            ;;
        us-stock|us_stock|usstock|us)
            shift
            test_us_stock "$@"
            ;;
        mixed|mix)
            shift
            test_mixed "$@"
            ;;
        single)
            shift
            test_single "$@"
            ;;
        dry-run|dryrun|dry)
            shift
            test_dry_run "$@"
            ;;
        full)
            shift
            test_full "$@"
            ;;
        quick|q)
            shift
            test_quick "$@"
            ;;
        code|recognition)
            shift
            test_code_recognition "$@"
            ;;
        yfinance|yf)
            shift
            test_yfinance_convert "$@"
            ;;
        syntax)
            shift
            test_syntax "$@"
            ;;
        flake8|lint)
            shift
            test_flake8 "$@"
            ;;
        all)
            shift
            test_all "$@"
            ;;
        help|--help|-h|*)
            echo "Usage: $0 [test scenario]"
            echo ""
            echo "Test scenarios:"
            echo "  market      - Market review only"
            echo "  a-stock     - A-share individual stock analysis"
            echo "  etf         - ETF analysis"
            echo "  hk-stock    - HK stock analysis"
            echo "  us-stock    - US stock analysis"
            echo "  mixed       - Mixed market analysis"
            echo "  single      - Single stock push mode"
            echo "  dry-run     - Fetch data only"
            echo "  full        - Full workflow"
            echo "  quick       - Quick test (recommended)"
            echo "  code        - Code recognition test"
            echo "  yfinance    - YFinance conversion test"
            echo "  syntax      - Syntax check"
            echo "  flake8      - Static analysis"
            echo "  all         - Run all tests"
            echo ""
            echo "Examples:"
            echo "  $0 quick     # Quick test"
            echo "  $0 us-stock  # Test US stocks"
            echo "  $0 code      # Test code recognition"
            echo "  $0 all       # Run all tests"
            ;;
    esac
}

main "$@"
