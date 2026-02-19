#!/usr/bin/env python3
"""
Test script for Property Comps Scraper
Tests the webhook endpoint with sample data
"""

import requests
import json
import sys

# Test data
TEST_DATA = {
    "address": "560 Lloyd Rd",
    "city": "Toms River",
    "state": "New Jersey",
    "zipCode": "08753"
}

def test_local():
    """Test local endpoint"""
    url = "http://localhost:8003/webhook"
    print(f"Testing local endpoint: {url}")
    print(f"Payload: {json.dumps(TEST_DATA, indent=2)}")
    print("\n" + "="*50 + "\n")
    
    try:
        response = requests.post(
            url,
            json=TEST_DATA,
            headers={"Content-Type": "application/json"},
            timeout=60
        )
        
        print(f"Status Code: {response.status_code}")
        print(f"\nResponse:")
        print(json.dumps(response.json(), indent=2))
        
        if response.status_code == 200:
            print("\n✓ Test passed!")
            return True
        else:
            print("\n✗ Test failed!")
            return False
            
    except requests.exceptions.ConnectionError:
        print("✗ Connection failed. Is the application running?")
        return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def test_production():
    """Test production endpoint"""
    url = "http://167.71.81.58/api/property-comps/webhook"
    print(f"Testing production endpoint: {url}")
    print(f"Payload: {json.dumps(TEST_DATA, indent=2)}")
    print("\n" + "="*50 + "\n")
    
    try:
        response = requests.post(
            url,
            json=TEST_DATA,
            headers={"Content-Type": "application/json"},
            timeout=60
        )
        
        print(f"Status Code: {response.status_code}")
        print(f"\nResponse:")
        print(json.dumps(response.json(), indent=2))
        
        if response.status_code == 200:
            print("\n✓ Test passed!")
            return True
        else:
            print("\n✗ Test failed!")
            return False
            
    except requests.exceptions.ConnectionError:
        print("✗ Connection failed. Is the application accessible?")
        return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def test_health():
    """Test health endpoint"""
    urls = [
        "http://localhost:8003/health",
        "http://167.71.81.58/api/property-comps/health"
    ]
    
    for url in urls:
        print(f"\nTesting health endpoint: {url}")
        try:
            response = requests.get(url, timeout=10)
            print(f"Status Code: {response.status_code}")
            print(f"Response: {response.json()}")
            
            if response.status_code == 200:
                print("✓ Health check passed!")
            else:
                print("✗ Health check failed!")
        except Exception as e:
            print(f"✗ Error: {e}")

if __name__ == "__main__":
    print("="*50)
    print("Property Comps Scraper - Test Script")
    print("="*50)
    print("\n")
    
    if len(sys.argv) > 1:
        mode = sys.argv[1].lower()
        if mode == "local":
            test_local()
        elif mode == "prod" or mode == "production":
            test_production()
        elif mode == "health":
            test_health()
        else:
            print("Usage: python test.py [local|prod|health]")
    else:
        print("Choose test mode:")
        print("1. Local (http://localhost:8003)")
        print("2. Production (http://167.71.81.58)")
        print("3. Health checks")
        print("4. All")
        
        choice = input("\nEnter choice (1-4): ").strip()
        
        if choice == "1":
            test_local()
        elif choice == "2":
            test_production()
        elif choice == "3":
            test_health()
        elif choice == "4":
            print("\n--- Health Checks ---")
            test_health()
            print("\n\n--- Local Test ---")
            test_local()
            print("\n\n--- Production Test ---")
            test_production()
        else:
            print("Invalid choice")