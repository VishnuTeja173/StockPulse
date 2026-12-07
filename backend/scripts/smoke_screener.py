from services.screener_service import run_ma_convergence_screener

print('Running Screener... (Checking Nifty 200 stocks)')
results = run_ma_convergence_screener(ma_periods=[20, 50, 200])
print(f'Found {len(results)} stocks where moving averages are within 5% AND price is within 5% of averages:')
for r in results[:8]:
    p_diff = r.get('price_diff_pct', 0)
    sign = "+" if p_diff > 0 else ""
    print(f"- {r['company_name']} ({r['symbol']}): Price INR {r['current_price']} | MAs: {r['mas']} | Spread: {r['diff_pct']}% | Price to MAs: {sign}{p_diff}%")
if len(results) > 8:
    print(f'...and {len(results)-8} more.')
