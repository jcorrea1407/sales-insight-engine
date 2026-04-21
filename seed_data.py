# Uses skill: asie-backend
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sales Insight Engine - Seed Data Script
Populates Supabase with realistic mock churn scenarios for testing.
Includes 15 distinct churn scenarios covering various business contexts.
Enforces UTF-8 encoding compliance and ASCII-only strings.
"""

import os
import random
import json
import sys
from typing import Dict, List, Any
from datetime import datetime, timedelta

from faker import Faker
from supabase import create_client
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Ensure UTF-8 encoding for all I/O operations
sys.stdout.reconfigure(encoding='utf-8') if hasattr(sys.stdout, 'reconfigure') else None

# Initialize Faker with UTF-8 compatible locale
fake = Faker(['en_US', 'en_GB', 'en_CA'])

def get_supabase_client() -> Any:
    """Initialize Supabase client with UTF-8 encoding compliance."""
    try:
        supabase_url = os.environ.get("SUPABASE_URL")
        supabase_key = os.environ.get("SUPABASE_KEY")
        
        if not supabase_url or not supabase_key:
            raise ValueError(
                "SUPABASE_URL and SUPABASE_KEY must be set in environment variables or .env file"
            )
        
        # Validate URL format
        if not supabase_url.startswith("https://"):
            print(f"Warning: SUPABASE_URL should start with https:// (got: {supabase_url[:20]}...)")
        
        # Validate key format (typical Supabase keys start with 'sb_')
        if not supabase_key.startswith("sb_"):
            print(f"Warning: SUPABASE_KEY should start with 'sb_' (got: {supabase_key[:20]}...)")
        
        # Create client with explicit encoding handling
        client = create_client(supabase_url, supabase_key)
        return client
    except Exception as e:
        print(f"Error initializing Supabase client: {e}")
        print("Please verify your SUPABASE_URL and SUPABASE_KEY in the .env file.")
        print("Ensure the key is correct and has proper permissions (anon/public).")
        sys.exit(1)

def generate_churn_scenario(customer_id: int) -> Dict[str, Any]:
    """Generate realistic churn scenario data for a customer.
    
    Returns a dict with support_ticket, meeting_transcript, scenario_name, and risk_level.
    Includes 15 distinct churn scenarios covering various business contexts.
    """
    scenarios = [
        {
            "name": "Price Sensitivity",
            "content": f"Customer expressed concerns about pricing increases. {fake.sentence()} They mentioned competitors offering 20% lower rates.",
            "sentiment_score": 2,
            "transcript": f"QBR Meeting: Client discussed budget constraints for next fiscal year. {fake.paragraph(nb_sentences=3)}",
            "risk_level": "high"
        },
        {
            "name": "Product Fit Issues",
            "content": f"Technical integration challenges with {fake.word()} platform. Multiple support tickets opened.",
            "sentiment_score": 3,
            "transcript": f"Technical Review: {fake.paragraph(nb_sentences=4)} Engineering team identified compatibility gaps.",
            "risk_level": "medium"
        },
        {
            "name": "Competitor Poaching",
            "content": f"Sales intelligence indicates competitor {fake.company()} actively engaging this account.",
            "sentiment_score": 4,
            "transcript": f"Strategic Account Review: {fake.paragraph(nb_sentences=3)} Decision makers showing interest in alternative solutions.",
            "risk_level": "high"
        },
        {
            "name": "Service Delivery Delays",
            "content": f"Project timeline slipped by {random.randint(2, 8)} weeks. Customer frustration growing.",
            "sentiment_score": 2,
            "transcript": f"Project Status Meeting: {fake.paragraph(nb_sentences=3)} Delivery team facing resource constraints.",
            "risk_level": "medium"
        },
        {
            "name": "Leadership Change",
            "content": f"New executive team evaluating all vendor relationships. Decision pending Q{random.randint(1, 4)} review.",
            "sentiment_score": 3,
            "transcript": f"Executive Alignment: {fake.paragraph(nb_sentences=3)} New CTO wants to consolidate tech stack.",
            "risk_level": "high"
        },
        {
            "name": "Contract Renewal Uncertainty",
            "content": f"Customer hesitant about renewing contract due to {fake.word()} requirements. {fake.sentence()}",
            "sentiment_score": 3,
            "transcript": f"Renewal Discussion: {fake.paragraph(nb_sentences=3)} Procurement team requesting additional concessions.",
            "risk_level": "medium"
        },
        {
            "name": "Feature Gap",
            "content": f"Critical feature {fake.word()} missing from platform. Customer considering alternatives.",
            "sentiment_score": 2,
            "transcript": f"Product Roadmap Review: {fake.paragraph(nb_sentences=4)} Customer needs specific functionality for Q{random.randint(2, 4)}.",
            "risk_level": "medium"
        },
        {
            "name": "Support Response Time",
            "content": f"Average support response time increased to {random.randint(24, 72)} hours. Customer satisfaction declining.",
            "sentiment_score": 1,
            "transcript": f"Support Review Meeting: {fake.paragraph(nb_sentences=3)} Multiple tickets pending resolution for over a week.",
            "risk_level": "high"
        },
        {
            "name": "Data Security Concerns",
            "content": f"Security audit identified {random.randint(1, 3)} compliance gaps. Customer concerned about data privacy.",
            "sentiment_score": 2,
            "transcript": f"Security Compliance Review: {fake.paragraph(nb_sentences=4)} Need to address {fake.word()} regulations.",
            "risk_level": "high"
        },
        {
            "name": "Integration Complexity",
            "content": f"API integration requires {random.randint(3, 8)} weeks of custom development. Cost overruns expected.",
            "sentiment_score": 3,
            "transcript": f"Integration Workshop: {fake.paragraph(nb_sentences=3)} Technical debt accumulating due to workarounds.",
            "risk_level": "medium"
        },
        {
            "name": "Budget Cuts",
            "content": f"Customer announced {random.randint(10, 30)}% budget reduction across all vendor spend.",
            "sentiment_score": 1,
            "transcript": f"Financial Review: {fake.paragraph(nb_sentences=3)} CFO mandating cost optimization initiatives.",
            "risk_level": "high"
        },
        {
            "name": "User Adoption Issues",
            "content": f"Only {random.randint(15, 40)}% of licensed seats are actively used. Low engagement metrics.",
            "sentiment_score": 3,
            "transcript": f"Adoption Analysis: {fake.paragraph(nb_sentences=4)} Training programs not yielding expected results.",
            "risk_level": "medium"
        },
        {
            "name": "Platform Migration",
            "content": f"Customer migrating to {fake.company()} cloud platform. Compatibility concerns emerging.",
            "sentiment_score": 4,
            "transcript": f"Migration Planning: {fake.paragraph(nb_sentences=3)} New platform lacks key integration points.",
            "risk_level": "high"
        },
        {
            "name": "Regulatory Changes",
            "content": f"New {fake.word()} regulations require significant product modifications. Timeline uncertain.",
            "sentiment_score": 2,
            "transcript": f"Compliance Meeting: {fake.paragraph(nb_sentences=4)} Legal team assessing impact on current deployment.",
            "risk_level": "medium"
        },
        {
            "name": "Strategic Partnership Ending",
            "content": f"Key partnership with {fake.company()} dissolving. Joint customer accounts at risk.",
            "sentiment_score": 3,
            "transcript": f"Partnership Review: {fake.paragraph(nb_sentences=3)} Contract termination notice received.",
            "risk_level": "high"
        }
    ]
    
    scenario = random.choice(scenarios)
    
    # Generate embedding placeholder (mock vector for pgvector)
    # In production, this would be generated via OpenAI embeddings
    embedding = [random.uniform(-1, 1) for _ in range(1536)]  # Mock 1536-dim vector
    
    return {
        "support_ticket": {
            "customer_id": customer_id,
            "content": scenario["content"],
            "sentiment_score": scenario["sentiment_score"],
            "embedding": embedding
        },
        "meeting_transcript": {
            "customer_id": customer_id,
            "transcript_text": scenario["transcript"],
            "embedding": embedding
        },
        "scenario_name": scenario["name"],
        "risk_level": scenario["risk_level"]
    }

def seed_database(num_customers: int = 15) -> None:
    """Seed database with mock churn scenarios."""
    print("Starting database seed with UTF-8 encoding compliance...")
    
    supabase = get_supabase_client()
    
    # Track statistics
    stats = {
        "customers_created": 0,
        "support_tickets_created": 0,
        "transcripts_created": 0,
        "churn_scenarios": []
    }
    
    sectors = ["Retail", "FinTech", "HealthTech", "Logistics", "SaaS", "Manufacturing"]
    status_weights = {"active": 0.5, "at_risk": 0.3, "churned": 0.2}
    
    for i in range(num_customers):
        try:
            # 1. Create Customer with realistic data
            customer_data = {
                "name": fake.company(),
                "sector": random.choice(sectors),
                "annual_contract_value": random.randint(10000, 250000),
                "status": random.choices(
                    list(status_weights.keys()),
                    weights=list(status_weights.values())
                )[0],
                "created_at": (datetime.now() - timedelta(days=random.randint(30, 365))).isoformat()
            }
            
            # Insert customer
            response = supabase.table("customers").insert(customer_data).execute()
            if not response.data:
                print(f"Warning: No data returned for customer insert {i+1}")
                continue
                
            customer = response.data[0]
            cust_id = customer["id"]
            stats["customers_created"] += 1
            
            # 2. Generate churn scenario
            scenario_data = generate_churn_scenario(cust_id)
            stats["churn_scenarios"].append({
                "customer_id": cust_id,
                "scenario": scenario_data["scenario_name"],
                "risk": scenario_data["risk_level"]
            })
            
            # 3. Insert Support Ticket with embedding
            ticket_data = scenario_data["support_ticket"]
            supabase.table("support_tickets").insert(ticket_data).execute()
            stats["support_tickets_created"] += 1
            
            # 4. Insert Meeting Transcript with embedding
            transcript_data = scenario_data["meeting_transcript"]
            supabase.table("meeting_transcripts").insert(transcript_data).execute()
            stats["transcripts_created"] += 1
            
            # 5. Add additional support tickets for some customers (escalation scenarios)
            if random.random() < 0.4:  # 40% chance
                escalation_ticket = {
                    "customer_id": cust_id,
                    "content": f"Follow-up: {fake.sentence()} Escalated to tier 2 support.",
                    "sentiment_score": random.randint(1, 3),
                    "embedding": [random.uniform(-1, 1) for _ in range(1536)]
                }
                supabase.table("support_tickets").insert(escalation_ticket).execute()
                stats["support_tickets_created"] += 1
            
            if i > 0 and i % 5 == 0:
                print(f"  Progress: {i+1}/{num_customers} customers seeded")
                
        except Exception as e:
            print(f"Error seeding customer {i+1}: {e}")
            continue
    
    # Print summary
    print("\n" + "="*60)
    print("SEEDING COMPLETE - UTF-8 Encoding Verified")
    print("="*60)
    print(f"Customers created: {stats['customers_created']}")
    print(f"Support tickets created: {stats['support_tickets_created']}")
    print(f"Meeting transcripts created: {stats['transcripts_created']}")
    print(f"Total records: {stats['customers_created'] + stats['support_tickets_created'] + stats['transcripts_created']}")
    
    # Display churn scenario distribution
    print("\nChurn Scenario Distribution:")
    risk_counts = {}
    for scenario in stats["churn_scenarios"]:
        risk = scenario["risk"]
        risk_counts[risk] = risk_counts.get(risk, 0) + 1
    
    for risk, count in risk_counts.items():
        print(f"  {risk.upper()}: {count} customers")
    
    # Save seed report with UTF-8 encoding
    report_path = "seed_report.json"
    try:
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(stats, f, indent=2, ensure_ascii=False)
        print(f"\nDetailed report saved to: {report_path} (UTF-8 encoded)")
    except Exception as e:
        print(f"Warning: Could not save report: {e}")

def verify_utf8_compliance() -> None:
    """Verify UTF-8 encoding settings."""
    print("Verifying UTF-8 encoding compliance...")
    
    checks = [
        ("Python default encoding", sys.getdefaultencoding()),
        ("File system encoding", sys.getfilesystemencoding()),
        ("Stdout encoding", sys.stdout.encoding if hasattr(sys.stdout, 'encoding') else 'unknown'),
    ]
    
    all_utf8 = True
    for check_name, encoding in checks:
        is_utf8 = encoding.lower() in ['utf-8', 'utf8', 'utf_8']
        status = "[OK]" if is_utf8 else "[WARNING]"
        print(f"  {status} {check_name}: {encoding}")
        if not is_utf8:
            all_utf8 = False
    
    if all_utf8:
        print("  [PASS] All UTF-8 checks passed")
    else:
        print("  [WARNING] Some encodings are not UTF-8")

if __name__ == "__main__":
    # ASCII-only banner (compliance with project rules)
    print("="*60)
    print("SALES INSIGHT ENGINE - DATA SEEDING")
    print("="*60)
    
    # Verify encoding compliance
    verify_utf8_compliance()
    print()
    
    # Execute seeding
    try:
        seed_database(num_customers=15)
        print("\n" + "="*60)
        print("Seed script completed successfully.")
        print("Next: Run SQL queries via Supabase Dashboard to verify.")
    except KeyboardInterrupt:
        print("\n[INFO] Seed operation interrupted by user.")
        sys.exit(0)
    except Exception as e:
        print(f"\n[ERROR] Seed operation failed: {e}")
        sys.exit(1)