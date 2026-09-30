"""
Test auto alert email — run this first to verify
python test_auto_alert.py
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

print("Testing Permaweld Auto Alert...")
print("=" * 40)

from run_daily_alerts import run
success = run()

if success:
    print("\n✅ Test successful! Check MD email inbox.")
else:
    print("\n❌ Test failed! Check .env file credentials.")
    print("\nRequired in .env file:")
    print("  GMAIL_USER=your_gmail@gmail.com")
    print("  GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx")
    print("  ALERT_TO_EMAIL=md_email@company.com")