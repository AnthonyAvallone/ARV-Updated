import os
import re
import requests
from flask import Flask, request, jsonify
from datetime import datetime, timedelta
from dotenv import load_dotenv
import logging
from serpapi import GoogleSearch

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# SERP_API_KEY = os.getenv('SERP_API_KEY') 
SERP_API_KEY = '2bd6055e24b0ab4236ba466cdad4a5db0a9cd545b5ac954cd4e7b982aefc5e6c'
N8N_WEBHOOK_URL = "https://n8n.profitwithanthonyavallone.com/webhook/98ac7c16-034d-4aef-aba1-c7551d6d0758"

def extract_number(text):
    """Extract numeric value from text string"""
    if not text:
        return None
    # Remove commas and extract first number
    match = re.search(r'[\d,]+', str(text))
    if match:
        return int(match.group().replace(',', ''))
    return None


def extract_beds_baths(text):
    """Extract beds and baths from property description"""
    beds = None
    baths = None
    
    if not text:
        return beds, baths
    
    # Look for patterns like "3 bd", "3 beds", "3 bed"
    bed_match = re.search(r'(\d+)\s*(?:bd|beds?|bedroom)', text.lower())
    if bed_match:
        beds = int(bed_match.group(1))
    
    # Look for patterns like "2 ba", "2 baths", "2 bath"
    bath_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:ba|baths?|bathroom)', text.lower())
    if bath_match:
        baths = float(bath_match.group(1))
    
    return beds, baths


def parse_sold_date(date_str):
    """Parse sold date and return datetime object"""
    if not date_str:
        return None
    
    try:
        # Handle various date formats
        date_str = date_str.lower().replace('sold ', '').strip()
        
        # Try common formats
        for fmt in ['%m/%d/%Y', '%m/%d/%y', '%B %d, %Y', '%b %d, %Y']:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        
        # Handle relative dates
        if 'day' in date_str:
            days = extract_number(date_str)
            if days:
                return datetime.now() - timedelta(days=days)
        elif 'month' in date_str:
            months = extract_number(date_str)
            if months:
                return datetime.now() - timedelta(days=months * 30)
    except Exception as e:
        logger.error(f"Error parsing date {date_str}: {e}")
    
    return None

def fetch_property_details_with_serp(address, city, state):
    """Use SERP API to fetch missing property details"""
    try:
        # Create a specific query for this property
        query = f'"{address}" {city} {state} sq ft'
        
        params = {
            "q": query,
            "api_key": SERP_API_KEY,
            "engine": "google",
            "num": 5
        }
        
        logger.info(f"Fetching missing details with SERP: {query}")
        search = GoogleSearch(params)
        results = search.get_dict()
        
        sqft = None
        sold_date = None
        
        if "organic_results" in results:
            for result in results["organic_results"]:
                snippet = result.get("snippet", "")
                title = result.get("title", "")
                combined = f"{title} {snippet}".lower()
                
                # Extract sqft
                if not sqft:
                    sqft_patterns = [
                        r'([\d,]+)\s*(?:sq\.?\s*ft|sqft|square\s*feet)',
                        r'([\d,]+)\s*sf\b',
                    ]
                    for pattern in sqft_patterns:
                        match = re.search(pattern, combined)
                        if match:
                            sqft = extract_number(match.group(1))
                            if sqft and sqft > 100:  # Sanity check
                                logger.info(f"SERP found sqft: {sqft}")
                                break
                
                # Extract sold date
                if not sold_date:
                    date_patterns = [
                        r'sold\s+(?:on\s+)?(\d{1,2}/\d{1,2}/\d{2,4})',
                        r'sold\s+(?:on\s+)?([a-z]+\s+\d{1,2},?\s+\d{4})',
                        r'last\s+sold\s+(\d{1,2}/\d{1,2}/\d{2,4})',
                    ]
                    for pattern in date_patterns:
                        match = re.search(pattern, combined)
                        if match:
                            sold_date = parse_sold_date(match.group(1))
                            if sold_date:
                                logger.info(f"SERP found sold date: {sold_date.strftime('%Y-%m-%d')}")
                                break
                
                if sqft and sold_date:
                    break
        
        return sqft, sold_date
        
    except Exception as e:
        logger.error(f"Error fetching details with SERP for {address}: {e}")
        return None, None

def search_subject_property(address, city, state, zip_code):
    """Search for subject property details using SERP API"""
    logger.info(f"Searching for subject property: {address}, {city}, {state} {zip_code}")
    
    # Construct optimized search query
    query = f"{address} {city} {state} {zip_code} property details price square footage"
    
    params = {
        "q": query,
        "api_key": SERP_API_KEY,
        "engine": "google",
        "num": 10
    }
    
    try:
        search = GoogleSearch(params)
        results = search.get_dict()

        logger.info(f"SERP API returned {len(results.get('organic_results', []))} results")
        if results.get('organic_results'):
            for i, result in enumerate(results['organic_results'][:3]):
                logger.info(f"Result {i}: Title: {result.get('title', '')}")
                logger.info(f"Result {i}: Snippet: {result.get('snippet', '')}")
                logger.info(f"Result {i}: Link: {result.get('link', '')}")
        
        property_details = {
            "address": f"{address}, {city}, {state} {zip_code}",
            "city": city,
            "state": state,
            "zip_code": zip_code,
            "property_type": None,
            "square_footage": None,
            "beds": None,
            "baths": None,
            "price": None
        }
        
        # Parse organic results
        if "organic_results" in results:
            for result in results["organic_results"]:
                snippet = result.get("snippet", "")
                title = result.get("title", "")
                combined_text = f"{title} {snippet}".lower()
                
                # Extract price
                # Extract price (avoid "price per square foot")
                if not property_details["price"]:
                    # Skip "price per sqft" or "price per square foot"
                    if 'price per sq' not in combined_text or 'list' in combined_text:
                        # Pattern 1: $XXX,XXX (but not after "per")
                        price_matches = re.findall(r'\$[\d,]+(?:,\d{3})*', combined_text)
                        for match in price_matches:
                            # Check if this price is not "price per sqft"
                            price_context = combined_text[max(0, combined_text.find(match)-20):combined_text.find(match)]
                            if 'per sq' not in price_context and 'per ft' not in price_context:
                                price_val = extract_number(match)
                                # Valid property prices are usually > $50k
                                if price_val and price_val > 50000:
                                    property_details["price"] = price_val
                                    logger.info(f"Found price: ${property_details['price']}")
                                    break
                
                # Extract square footage
                if not property_details["square_footage"]:
                    # Try various sqft patterns
                    sqft_patterns = [
                        r'([\d,]+)\s*(?:sq\.?\s*ft|sqft|square\s*feet)',
                        r'([\d,]+)\s*sf\b',
                        r'([\d,]+)sf',
                    ]
                    for pattern in sqft_patterns:
                        sqft_match = re.search(pattern, combined_text)
                        if sqft_match:
                            property_details["square_footage"] = extract_number(sqft_match.group(1))
                            logger.info(f"Found sqft: {property_details['square_footage']}")
                            break
                
                # Extract beds and baths
                if not property_details["beds"] or not property_details["baths"]:
                    beds, baths = extract_beds_baths(combined_text)
                    if beds and not property_details["beds"]:
                        property_details["beds"] = beds
                    if baths and not property_details["baths"]:
                        property_details["baths"] = baths
                
                # Extract property type
                if not property_details["property_type"]:
                    for prop_type in ["single family", "condo", "townhouse", "multi-family", "apartment"]:
                        if prop_type in combined_text:
                            property_details["property_type"] = prop_type.title()
                            break
                
                # Break if we have all details
                if all([property_details["price"], property_details["square_footage"], 
                       property_details["beds"], property_details["baths"]]):
                    break
        
        logger.info(f"Subject property details: {property_details}")
        return property_details
    
    except Exception as e:
        logger.error(f"Error searching subject property: {e}")
        return None
def search_subject_property_alternative(address, city, state, zip_code):
    """Alternative search using real estate specific queries"""
    logger.info(f"Trying alternative search for: {address}, {city}, {state}")
    
    property_details = {
        "address": f"{address}, {city}, {state} {zip_code}",
        "city": city,
        "state": state,
        "zip_code": zip_code,
        "property_type": None,
        "square_footage": None,
        "beds": None,
        "baths": None,
        "price": None
    }
    
    # Try multiple search queries
    queries = [
        f"site:zillow.com {address} {city} {state}",
        f"site:realtor.com {address} {city} {state}",
        f"site:redfin.com {address} {city} {state}",
        f"\"{address}\" {city} {state} zillow",
    ]
    
    for query in queries:
        try:
            params = {
                "q": query,
                "api_key": SERP_API_KEY,
                "engine": "google",
                "num": 5
            }
            
            search = GoogleSearch(params)
            results = search.get_dict()
            
            logger.info(f"Alternative query '{query}' returned {len(results.get('organic_results', []))} results")
            
            if "organic_results" in results:
                for result in results["organic_results"]:
                    snippet = result.get("snippet", "")
                    title = result.get("title", "")
                    link = result.get("link", "")
                    combined_text = f"{title} {snippet}".lower()
                    
                    logger.info(f"Checking result: {title[:50]}...")
                    
                    # Extract price
                    if not property_details["price"]:
                        price_match = re.search(r'\$[\d,]+(?:,\d{3})*', combined_text)
                        if price_match:
                            property_details["price"] = extract_number(price_match.group())
                            logger.info(f"Found price: ${property_details['price']}")
                    
                    # Extract square footage
                    if not property_details["square_footage"]:
                        sqft_match = re.search(r'([\d,]+)\s*(?:sq\.?\s*ft|sqft|sf\b)', combined_text)
                        if sqft_match:
                            property_details["square_footage"] = extract_number(sqft_match.group(1))
                            logger.info(f"Found sqft: {property_details['square_footage']}")
                    
                    # Extract beds and baths
                    if not property_details["beds"] or not property_details["baths"]:
                        beds, baths = extract_beds_baths(combined_text)
                        if beds and not property_details["beds"]:
                            property_details["beds"] = beds
                            logger.info(f"Found beds: {beds}")
                        if baths and not property_details["baths"]:
                            property_details["baths"] = baths
                            logger.info(f"Found baths: {baths}")
                    
                    # Extract property type
                    if not property_details["property_type"]:
                        for prop_type in ["single family", "single-family", "condo", "townhouse", "multi-family", "apartment", "home"]:
                            if prop_type in combined_text:
                                property_details["property_type"] = "Single Family" if "single" in prop_type or prop_type == "home" else prop_type.title()
                                logger.info(f"Found type: {property_details['property_type']}")
                                break
                    
                    # If we found enough data, return
                    if property_details["price"] and property_details["square_footage"] and property_details["beds"]:
                        return property_details
        
        except Exception as e:
            logger.error(f"Error in alternative search with query '{query}': {e}")
            continue
    
    return property_details

def search_comparable_properties(city, state, property_type, sqft, beds, baths):
    """Search for comparable properties using SERP API"""
    logger.info(f"Searching for comparables in {city}, {state}")
    
    comparable_properties = []

    # Construct optimized search queries for different sites
    current_year = datetime.now().year
    last_year = current_year - 1
    
    # Format beds/baths for queries
    beds_text = f"{beds} bed" if beds else ""
    bath_num = int(baths) if baths == int(baths) else baths
    baths_text = f"{bath_num} bath" if baths else ""
    
    search_queries = [
        # Realtor.com - best for sold data with price per sqft
        # f'site:realtor.com "{city}" "{state}" "sold" "{beds_text}" "{baths_text}" "price per sqft" {current_year}',
        f'site:realtor.com "{city}" "{state}" "sold" "{beds_text}" "{baths_text}" "price per sqft" {last_year}',
        # Redfin
        f'site:redfin.com "{city}" "{state}" "{property_type}" "sold" "{beds_text}" "{baths_text}" {current_year}',
        # Highrises (good for price per sqft)
        f'site:highrises.com "{city}" "{state}" "sold" "price per sqft"',
        # Zillow
        f'site:zillow.com {city} {state} recently sold {beds}bd {bath_num}ba',
    ]
    
    logger.info(f"Searching with {len(search_queries)} different query variations")
    serp_fetch_count = 0  
    MAX_SERP_FETCHES = 3
    
    for query in search_queries:
        try:
            params = {
                "q": query,
                "api_key": SERP_API_KEY,
                "engine": "google",
                "num": 20
            }
            
            search = GoogleSearch(params)
            results = search.get_dict()

            logger.info(f"Query: {query}")
            logger.info(f"Found {len(results.get('organic_results', []))} results for comparables")
            
            if "organic_results" in results:
                for result in results["organic_results"]:
                    link = result.get("link", "")
                    snippet = result.get("snippet", "")
                    title = result.get("title", "")
                    combined_text = f"{title} {snippet}"
                    
                    logger.info(f"--- Parsing result ---")
                    logger.info(f"Title: {title}")
                    logger.info(f"Snippet: {snippet}")
                    logger.info(f"Link: {link}")
                    
                    # Skip category/search pages
                    skip_patterns = ['/show-recently-sold', '/cheap-homes', '/beds-', 
                                   '/realestateandhomes-search', '/neighborhood', '/filter',
                                   '/city/', '/county/', '/minorcivildivision/']
                    if any(pattern in link.lower() for pattern in skip_patterns):
                        logger.info(f"Skipping category page: {link}")
                        continue
                    
                    # Must be from real estate sites
                    if not any(site in link.lower() for site in ["zillow.com", "realtor.com", "redfin.com", "highrises.com"]):
                        logger.info(f"Skipping non-real estate site: {link}")
                        continue
                    

                    comp_price = None
                    
                    # Pattern 1: "Last sold. $620K in 2025" or "Sold. $585,000"
                    sold_price_match = re.search(r'(?:last\s+)?sold[.:\s]+\$?([\d,]+\.?\d*[kKmM]?)', combined_text.lower())
                    if sold_price_match:
                        price_str = sold_price_match.group(1).upper()
                        
                        if 'K' in price_str:
                            comp_price = int(float(price_str.replace('K', '').replace(',', '')) * 1000)
                        elif 'M' in price_str:
                            comp_price = int(float(price_str.replace('M', '').replace(',', '')) * 1000000)
                        else:
                            comp_price = extract_number(price_str)
                        logger.info(f"Found sold price: ${comp_price}")
                    
                    # Pattern 2: Generic $XXX,XXX
                    if not comp_price:
                        price_match = re.search(r'\$[\d,]+', combined_text)
                        if price_match:
                            comp_price = extract_number(price_match.group())
                            logger.info(f"Found price (generic): ${comp_price}")
                    
       
                    comp_sqft = None
                    sqft_patterns = [
                        r'([\d,]+)\s*(?:sq\.?\s*ft|sqft|square\s*feet)',  # 1,244 sq ft
                        r'([\d,]+)\s*sf\b',  # 1,244 sf
                        r'(\d+)sf',  # 1244sf
                        r'(\d{3,5})\s+sq',  # 1244 sq 
                    ]
                    
                    for pattern in sqft_patterns:
                        sqft_match = re.search(pattern, combined_text.lower())
                        if sqft_match:
                            potential_sqft = extract_number(sqft_match.group(1))
                            # Validate sqft is reasonable (100-10000)
                            if potential_sqft and 100 < potential_sqft < 10000:
                                comp_sqft = potential_sqft
                                logger.info(f"Found comp sqft: {comp_sqft}")
                                break
                    
                    if not comp_sqft:
                        logger.info(f"No sqft found in text")
                    
                    price_per_sqft = None
                    price_per_sqft_patterns = [
                        r'price\s+per\s+sqft[.:\s]*\$?(\d+)',  # Price per sqft. $249
                        r'price\s+per\s+sq\.?\s*ft[.:\s]*\$?(\d+)',  # Price per sq ft: $249
                        r'\$(\d+)\s*(?:/|per)\s*(?:sq\.?\s*ft|sqft)',  # $249/sqft or $249 per sqft
                    ]
                    
                    for pattern in price_per_sqft_patterns:
                        match = re.search(pattern, combined_text.lower())
                        if match:
                            price_per_sqft = int(match.group(1))
                            logger.info(f"Found price per sqft: ${price_per_sqft}")
                            break
                    
                    # Calculate price per sqft if we have both price and sqft
                    if not price_per_sqft and comp_price and comp_sqft:
                        price_per_sqft = round(comp_price / comp_sqft)
                        logger.info(f"Calculated price per sqft: ${price_per_sqft}")
                    
                    comp_beds, comp_baths = extract_beds_baths(combined_text)
                    
                    address_match = re.search(r'\d+[^,\n]+(?:st|street|rd|road|ave|avenue|dr|drive|blvd|boulevard|ln|lane|way|ct|court|ter|terrace|pl|place)', 
                                            title, re.IGNORECASE)
                    comp_address = address_match.group().strip() if address_match else "Address not found"
                    
                    sold_date = None
                    sold_date_patterns = [
                        # "Last sold. $620K in 2025" or "sold in 2025"
                        r'sold[^,\.]*in\s+(\d{4})',
                        # "sold on 07/15/2025" or "last sold 07/15/2025"
                        r'(?:last\s+)?sold\s+(?:on\s+)?(\d{1,2}/\d{1,2}/\d{2,4})',
                        # "sold: 12/15/2024"
                        r'sold[:\s]+(\d{1,2}/\d{1,2}/\d{2,4})',
                        # Month format: "sold Jan 15, 2024"
                        r'sold\s+(?:on\s+)?([a-z]+\s+\d{1,2},?\s+\d{4})',
                    ]
                    
                    for pattern in sold_date_patterns:
                        sold_date_match = re.search(pattern, combined_text.lower())
                        if sold_date_match:
                            date_str = sold_date_match.group(1)
                            
                            # If only year, create date as Jan 1 of that year
                            if re.match(r'^\d{4}$', date_str):
                                sold_date = datetime(int(date_str), 1, 1)
                                logger.info(f"Found sold year: {date_str} (using Jan 1)")
                            else:
                                sold_date = parse_sold_date(date_str)
                                if sold_date:
                                    logger.info(f"Found sold date: {sold_date.strftime('%Y-%m-%d')}")
                            
                            if sold_date:
                                break
                    
                    if not sold_date:
                        logger.info(f"No sold date found in text")

                    if (not comp_sqft or not sold_date) and comp_address != "Address not found":
                        if serp_fetch_count < MAX_SERP_FETCHES:
                            logger.info(f"Attempting to fetch missing data with SERP for: {comp_address}")
                            serp_sqft, serp_sold_date = fetch_property_details_with_serp(comp_address, city, state)
                            serp_fetch_count += 1
                            
                            if serp_sqft and not comp_sqft:
                                comp_sqft = serp_sqft
                                # Recalculate price per sqft if we now have sqft
                                if not price_per_sqft and comp_price:
                                    price_per_sqft = round(comp_price / comp_sqft)
                                logger.info(f"Fetched sqft with SERP: {comp_sqft}")
                            
                            if serp_sold_date and not sold_date:
                                sold_date = serp_sold_date
                                logger.info(f"Fetched sold date with SERP: {sold_date.strftime('%Y-%m-%d')}")
                    

                    
                    # Must have price, beds, and baths
                    if not (comp_price and comp_beds and comp_baths):
                        logger.info(f"Skipping - missing required fields (price/beds/baths)")
                        continue
                    
                    # Validate bath count
                    if comp_baths > 10:
                        logger.info(f"Skipping - invalid bath count: {comp_baths}ba")
                        continue
                    
                    # Must match beds and baths exactly
                    if comp_beds != beds or comp_baths != baths:
                        logger.info(f"Skipping - beds/baths mismatch: {comp_beds}bd/{comp_baths}ba vs {beds}bd/{baths}ba")
                        continue
                    
                    # Check if sold within 365 days (if we have sold date)
                    # days_since_sold = None
                    # if sold_date:
                    #     days_since_sold = (datetime.now() - sold_date).days
                    #     if days_since_sold > 365:  # Extended to 1 year
                    #         logger.info(f"Skipping - sold {days_since_sold} days ago (>365)")
                    #         continue
                    
                    # Check if similar sqft (if we have both)
                    # if sqft and comp_sqft:
                    #     sqft_diff = abs(comp_sqft - sqft) / sqft
                    #     if sqft_diff > 0.3:  # More than 30% difference
                    #         logger.info(f"Skipping - sqft diff {sqft_diff:.2%} (>30%)")
                    #         continue
                    
                    logger.info(f"✓ Adding comparable: {comp_address} - ${comp_price}")

                    comparable_properties.append({
                        "address": comp_address,
                        "sold_date": sold_date.strftime("%Y-%m-%d") if sold_date else "Unknown",
                        "price": comp_price,
                        "square_footage": comp_sqft,
                        "price_per_sqft": price_per_sqft,  
                        "beds": comp_beds,
                        "baths": comp_baths,
                        "url": link
                    })
                    
                    # Stop early if we have enough comparables
                    if len(comparable_properties) >= 10:
                        logger.info(f"Found {len(comparable_properties)} comparables, stopping search early")
                        break
            
            # Break outer loop if we have enough
            if len(comparable_properties) >= 10:
                break
        
        except Exception as e:
            logger.error(f"Error searching comparables with query '{query}': {e}")
            continue
    
    # Sort by days since sold (prefer recently sold)
    comparable_properties.sort(key=lambda x: x.get("days_since_sold") if x.get("days_since_sold") is not None else 999)
    
    # Return top 5 comparables
    logger.info(f"Found total of {len(comparable_properties)} comparables before limiting to 5")
    return comparable_properties[:5]

# def send_to_n8n_webhook(data):
#     """Send data to n8n webhook"""
#     try:
#         response = requests.post(
#             N8N_WEBHOOK_URL,
#             json=data,
#             headers={"Content-Type": "application/json"},
#             timeout=30
#         )
#         response.raise_for_status()
#         logger.info(f"Data sent to n8n webhook successfully. Status: {response.status_code}")
#         return True
#     except Exception as e:
#         logger.error(f"Error sending data to n8n webhook: {e}")
#         return False


@app.route('/webhook', methods=['POST'])
def webhook():
    """Receive webhook from GHL and process property data"""
    try:
        # Get data from GHL webhook
        data = request.json
        logger.info(f"Received webhook data: {data}")
        
        # Validate required fields
        required_fields = ['address', 'city', 'state', 'zipCode']
        if not all(field in data for field in required_fields):
            return jsonify({"error": "Missing required fields"}), 400
        
        address = data['address']
        city = data['city']
        state = data['state']
        zip_code = data['zipCode']
        
        # Step 1: Search for subject property details
        subject_property = search_subject_property(address, city, state, zip_code)
        
        if not all([subject_property.get("price"), subject_property.get("square_footage"), 
                   subject_property.get("beds"), subject_property.get("baths")]):
            logger.info("Primary search incomplete, trying alternative search methods...")
            alt_property = search_subject_property_alternative(address, city, state, zip_code)
            
            # Merge results, preferring non-None values
            for key in subject_property:
                if subject_property[key] is None and alt_property.get(key) is not None:
                    subject_property[key] = alt_property[key]
        
        if not subject_property:
            return jsonify({"error": "Could not find subject property details"}), 404
        
        # Step 2: Search for comparable properties
        comparables = []
        if all([subject_property.get("property_type"), 
                subject_property.get("beds"), 
                subject_property.get("baths")]):
            
            comparables = search_comparable_properties(
                city=subject_property["city"],
                state=subject_property["state"],
                property_type=subject_property["property_type"],
                sqft=subject_property["square_footage"],
                beds=subject_property["beds"],
                baths=subject_property["baths"]
            )
        
        # Step 3: Prepare response data
        response_data = {
            "subject_property": subject_property,
            "comparable_properties": comparables,
            "total_comparables_found": len(comparables),
            "status": 'success',
            "timestamp": datetime.now().isoformat()
        }
        
        # Step 4: Send to n8n webhook
        # send_to_n8n_webhook(response_data)
        logger.info(f"Returning data with {len(comparables)} comparables to GHL webhook")
        return jsonify(response_data), 200

    
    except Exception as e:
        logger.error(f"Error processing webhook: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({"status": "healthy", "service": "property_comps_scraper"}), 200


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8003, debug=False)