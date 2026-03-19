import asyncio
import logging
from app.integrations.facebook_ads.client import FacebookAdsClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

import requests

def get_long_lived_token(app_id, app_secret, short_token):
    url = "https://graph.facebook.com/v19.0/oauth/access_token"
    params = {
        "grant_type": "fb_exchange_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "fb_exchange_token": short_token
    }
    
    response = requests.get(url, params=params)
    data = response.json()
    
    if "access_token" in data:
        print("Success! Your long-lived token is:")
        print(data["access_token"])
        print(f"Expires in approximately: {data.get('expires_in', 0) // 86400} days")
        return data["access_token"]
    else:
        print("Error:", data)
        return None

# # Your details from Meta Developers
# APP_ID = '1234567890'
# APP_SECRET = 'your_app_secret_here'
# SHORT_TOKEN = 'your_short_lived_token_here'

# long_token = get_long_lived_token(APP_ID, APP_SECRET, SHORT_TOKEN)


async def test_facebook_data():
    # Replace these with your actual credentials
    credentials = {
        "FACEBOOK_ACCESS_TOKEN": "EAAXMYR9si3IBQ8C7bqJUlTOg1ZBrshjSntEaKGTmRzIllqFrLbZBC79EmlNTGCzRh5m9TLZBsxTqscr9L8CCd0c63mS54G8p0fyIHV1CUI5syWPHDQrPPc3zmhAZBEZBaZBgXQHBoPUpscrTOScmlWNKbJ4kbmjhhZA5O5r5GrXlZBoRdvzvuYbY1qoE8T8o8gZDZD",
        "FACEBOOK_APP_ID": "1632092394654578",
        "FACEBOOK_APP_SECRET": "dc8460cee7e55e32c9f7bc701a28f240",
        "FACEBOOK_AD_ACCOUNT_ID": "993409408849230"  # This is the actual account ID (usually a number)
    }
    
    # Dates to query
    start_date = "2024-01-01"
    end_date = "2024-01-31"
    
    print(f"Testing FacebookAdsClient with Ad Account ID: {credentials.get('FACEBOOK_AD_ACCOUNT_ID')}")
    print(f"Date range: {start_date} to {end_date}")
    
    try:
        account_id = credentials.get("FACEBOOK_AD_ACCOUNT_ID")
        if not account_id:
            account_id = credentials.get("FACEBOOK_APP_ID")
            
        async with FacebookAdsClient(credentials) as client:
            # 1. Test Authentication
            print("\n1. Testing Authentication...")
            is_auth = await client.authenticate()
            print(f"Authentication success: {is_auth}")
            
            if not is_auth:
                print("Failed to authenticate. Please check your credentials.")
                return
            
            # 2. Test Fetching Data
            print("\n2. Testing fetch_insights_df...")
            df = await client.fetch_insights_df(
                account_id=account_id,
                date_from=start_date,
                date_to=end_date,
                level="campaign"
            )
            
            print(f"\nSuccessfully fetched data!")
            print(f"Number of records: {len(df)}")
            
            if not df.empty:
                print("\nColumns found:")
                print(df.columns.tolist())
                print("\nSample Data (first 2 rows):")
                print(df.head(2).to_string())
            else:
                print("\nDataFrame is empty. No data found for this period/account.")
                
    except Exception as e:
        print(f"\nError during testing: {str(e)}")

if __name__ == "__main__":
    asyncio.run(test_facebook_data())
