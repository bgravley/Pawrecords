#!/usr/bin/env python3
from pathlib import Path
import re
from datetime import date
import json
import xml.etree.ElementTree as ET

migration = Path('supabase/migrations/20261018160000_pet_travel_knowledge_system.sql').read_text(encoding='utf-8').lower()
index_migration = Path('supabase/migrations/20261018164500_index_pet_travel_knowledge_foreign_keys.sql').read_text(encoding='utf-8').lower()
us_guide_migration = Path('supabase/migrations/20261018170000_publish_canada_to_united_states_guide.sql').read_text(encoding='utf-8').lower()
api = Path('api/travel-requirements.js').read_text(encoding='utf-8')
ai = Path('api/ai-travel.js').read_text(encoding='utf-8')
hub = Path('public/pet-travel-requirements/index.html').read_text(encoding='utf-8')
finder = Path('public/pet-travel-requirements/finder.js').read_text(encoding='utf-8')
timeline = Path('src/lib/travelTimeline.js').read_text(encoding='utf-8')
travel = Path('src/Travel.jsx').read_text(encoding='utf-8')
us_guide = Path('public/pet-travel-requirements/united-states/index.html').read_text(encoding='utf-8')
gb_guide = Path('public/pet-travel-requirements/great-britain/index.html').read_text(encoding='utf-8')
japan_guide = Path('public/pet-travel-requirements/japan/index.html').read_text(encoding='utf-8')
australia_guide = Path('public/pet-travel-requirements/australia/index.html').read_text(encoding='utf-8')
mexico_guide = Path('public/pet-travel-requirements/mexico/index.html').read_text(encoding='utf-8')
screwworm_guide = Path('public/us-mexico-screwworm-dog-travel.html').read_text(encoding='utf-8')
sitemap = Path('public/sitemap.xml').read_text(encoding='utf-8')

# Keep editorial modification dates consistent across visible metadata, schema and sitemap.
modified_match = re.search(r'<meta property="article:modified_time" content="(\d{4}-\d{2}-\d{2})"', screwworm_guide)
screwworm_modified = modified_match.group(1) if modified_match else None
try:
    date.fromisoformat(screwworm_modified or '')
    article_schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', screwworm_guide).group(1))
    sitemap_root = ET.fromstring(sitemap)
    ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
    sitemap_dates = {url.findtext('s:loc', namespaces=ns): url.findtext('s:lastmod', namespaces=ns)
                     for url in sitemap_root.findall('s:url', ns)}
    screwworm_dates_match = (
        article_schema.get('dateModified') == screwworm_modified
        and sitemap_dates.get('https://www.yourpetpass.com/us-mexico-screwworm-dog-travel.html') == screwworm_modified
    )
except (ValueError, AttributeError, ET.ParseError):
    screwworm_dates_match = False

tables = (
    'travel_jurisdictions', 'travel_sources', 'travel_requirements',
    'travel_requirement_versions', 'travel_guide_candidates', 'travel_route_demand',
)

checks = []
for table in tables:
    checks.extend([
        (f'create table if not exists public.{table}' in migration, f'{table}: migration creates the table'),
        (f'alter table public.{table} enable row level security' in migration, f'{table}: RLS is enabled'),
        (f'revoke all privileges on table public.{table} from public, anon, authenticated' in migration,
         f'{table}: browser roles have no direct table privileges'),
    ])

checks.extend([
    (index_migration.count('create index if not exists') == 6,
     'all foreign keys flagged by the database advisor have covering indexes'),
    ('grant select, insert, update, delete on table public.travel_requirements to service_role' in migration,
     'explicit service-role grant survives the October 2026 Data API change'),
    ('security definer' in migration and 'set search_path = \'\'' in migration,
     'aggregate-demand RPC uses a fixed empty search path'),
    ('revoke execute on function public.record_travel_route_demand(text, text, text, text) from public, anon, authenticated' in migration,
     'aggregate-demand RPC is not callable by browser roles'),
    ("'draft',\n      true" in migration,
     'new route candidates remain draft and no-index'),
    ('review_state=eq.published' in api and 'review_state=eq.source_verified' in api,
     'public API queries published requirements and verified sources only'),
    ('publishedKnowledge(requirements, sources)' in api,
     'public API applies a second in-process publication gate'),
    ('origin_jurisdiction_id=eq.${candidate.origin_jurisdiction_id}' in api,
     'public API keeps destination requirements scoped to the published guide origin'),
    ('SUPABASE_SERVICE_KEY' in api and 'SUPABASE_SERVICE_KEY' not in hub and 'SUPABASE_SERVICE_KEY' not in finder,
     'service credentials stay server-side'),
    ('record_travel_route_demand' in ai and 'p_origin_country' in ai,
     'authenticated trip research records aggregate route demand'),
    ('user_id' not in ai[ai.find('async function recordRouteDemand'):ai.find('// ── GPT-4o')],
     'route demand does not store a user identity'),
    ('name="origin"' in hub and 'name="destination"' in hub and 'name="species"' in hub and 'name="departure"' in hub,
     'destination finder collects the route inputs needed to start a trip'),
    ('Build my trip requirements' in hub and '/api/travel-requirements?destination=' in finder,
     'destination finder uses the reviewed-guide lookup'),
    ('tripIntentFromSearch' in travel and 'destinationCountry' in finder and 'departureDate' in finder,
     'missing-destination route details carry into the new-trip form'),
    ('/api/travel-research-candidate' not in finder and 'record_travel_route_demand' not in finder,
     'public finder cannot write research candidates or demand directly'),
    ('calculateRequirementWindow' in timeline and "!['before_departure', 'before_arrival'].includes(direction)" in timeline,
     'timeline date math is deterministic and does not invent unknown event dates'),
    ('fee_amount numeric' in migration and 'fee_source_updated_at date' in migration,
     'exact official fees have amount, currency/basis, and source-date fields'),
    ('estimated_fee' not in migration and 'trip_cost' not in migration,
     'knowledge system does not introduce estimated fees or a trip-cost calculator'),
    ("'/pet-travel-requirements/united-states/'" in us_guide_migration and
     "'published', false" in us_guide_migration,
     'Canada-to-U.S. demand is promoted through the reviewed publication gate'),
    ("status = 'withdrawn'" in us_guide_migration and 'superseded by the reviewed combined' in us_guide_migration,
     'duplicate air and land candidates stay private and are superseded explicitly'),
    ('cdc dog import form' in us_guide.lower() and 'six-month' in us_guide.lower() and
     'air travel from canada' in us_guide.lower() and 'land travel from canada' in us_guide.lower(),
     'United States guide covers the reviewed dog decision point and both requested modes'),
    ('cdc does not require proof of rabies vaccination' in us_guide.lower() and
     'hawaii and guam' in us_guide.lower(),
     'United States guide keeps cat federal and destination rules distinct'),
    ('including service animals and dogs returning to the united states' in us_guide.lower() and
     'service-animal status should remain separate' in us_guide.lower(),
     'service classification remains separate from physical travel arrangement'),
    ('fee_amount, fee_currency, fee_basis, fee_source_updated_at' in us_guide_migration and
     "0::numeric, 'usd', 'per cdc dog import form', '2024-07-22'::date" in us_guide_migration,
     'the official free CDC form is stored as an exact sourced fee without a trip total'),
    (re.search(r'official sources reviewed [a-z]+ [0-9]{1,2}, 20[0-9]{2}', us_guide.lower()) and
     len(re.findall(r'checked [a-z]+ [0-9]{1,2}, 20[0-9]{2}', us_guide.lower())) >= 7,
     'the guide displays its review date and at least seven dated source checks'),
    ('/pet-travel-requirements/united-states/' in hub and
     'https://www.yourpetpass.com/pet-travel-requirements/united-states/' in sitemap,
     'the reviewed United States guide is discoverable from the hub and sitemap'),
    ('/pet-travel-requirements/great-britain/' in hub and
     'https://www.yourpetpass.com/pet-travel-requirements/great-britain/' in sitemap and
     re.search(r'"dateModified":"20[0-9]{2}-[0-9]{2}-[0-9]{2}"', gb_guide),
     'Great Britain guide is current and discoverable from the hub and sitemap'),
    ('microchipped before' in gb_guide.lower() and '21 full days' in gb_guide.lower() and
     'nobivac nxt rabies' in gb_guide.lower() and 'aphis.usda.gov' in gb_guide.lower(),
     'Great Britain guide separates microchip, rabies timing, and current vaccine-product rules'),
    ('great britain pet health certificate' in gb_guide.lower() and '30 days' in gb_guide.lower() and
     'within 10 days of arrival' in gb_guide.lower() and 'tapeworm' in gb_guide.lower() and
     '120 hours' in gb_guide.lower(),
     'Great Britain guide covers certificate timing and the dog treatment window'),
    ('official sources reviewed december 19, 2026' in gb_guide.lower() and
     'YourPetPass Travel Desk' in gb_guide and 'Brandon Gravley' not in gb_guide,
     'Great Britain guide has dated official sources and organizational attribution'),
    ('/pet-travel-requirements/japan/' in hub and
     'https://www.yourpetpass.com/pet-travel-requirements/japan/' in sitemap and
     re.search(r'"dateModified":"20[0-9]{2}-[0-9]{2}-[0-9]{2}"', japan_guide),
     'Japan guide is current and discoverable from the hub and sitemap'),
    ('before the first rabies vaccination' in japan_guide.lower() and
     'at least 91 days old' in japan_guide.lower() and 'more than 30 days' in japan_guide.lower() and
     '0.5 iu/ml' in japan_guide.lower() and '180 days' in japan_guide.lower(),
     'Japan guide covers the microchip, vaccine age/sequence, titer threshold and wait'),
    ('40 days before arrival' in japan_guide.lower() and
     'within 10 days before boarding' in japan_guide.lower() and
     'form ac' in japan_guide.lower() and 'aphis' in japan_guide.lower(),
     'Japan guide covers advance notice and current U.S. certificate steps'),
    ('official sources reviewed december 10, 2026' in japan_guide.lower() and
     'YourPetPass Travel Desk' in japan_guide and 'Brandon Gravley' not in japan_guide,
     'Japan guide has dated official sources and organizational attribution'),
    ('/pet-travel-requirements/mexico/' in hub and
     'https://www.yourpetpass.com/pet-travel-requirements/mexico/' in sitemap and
     '<lastmod>2026-12-11</lastmod>' in sitemap[sitemap.find('https://www.yourpetpass.com/pet-travel-requirements/mexico/'):sitemap.find('https://www.yourpetpass.com/pet-travel-requirements/mexico/')+125],
     'Mexico guide is discoverable from the hub and sitemap with a current lastmod'),
    ('within 5 days before travel' in mexico_guide.lower() and
     'does not need aphis endorsement' in mexico_guide.lower() and
     'a pet cat' in mexico_guide.lower() and 'czi' in mexico_guide.lower() and 'oisa' in mexico_guide.lower(),
     'Mexico guide distinguishes current dog and cat entry documents and arrival inspection'),
    ('official sources reviewed december 11, 2026' in mexico_guide.lower() and
     'YourPetPass Travel Desk' in mexico_guide and 'Brandon Gravley' not in mexico_guide,
     'Mexico guide carries a source date and organizational attribution'),
    ('dateModified":"2026-12-11' in mexico_guide and
     'within 5 days before travel' in screwworm_guide.lower() and
     'does not need aphis endorsement' in screwworm_guide.lower() and
     'Brandon Gravley' not in screwworm_guide,
     'narrow screwworm checklist reflects current USDA timing and issuer details'),
    ('/pet-travel-requirements/mexico/' in screwworm_guide and
     screwworm_dates_match,
     'screwworm article cross-links the Mexico guide and has matching modification dates'),
    ('Choose the U.S. return pathway before leaving' in screwworm_guide and
     'https://www.cdc.gov/importation/dogs/us-vaccinated-high-risk-countries.html' in screwworm_guide and
     'https://www.cdc.gov/importation/dogs/foreign-vaccinated-high-risk-countries.html' in screwworm_guide,
     'screwworm article links distinct CDC return pathways'),
])

checks.extend([
    ('/pet-travel-requirements/australia/' in hub and
     sitemap_dates.get('https://www.yourpetpass.com/pet-travel-requirements/australia/') == '2026-12-18',
     'Australia guide is linked from the directory and dated in the sitemap'),
    (all(term in australia_guide for term in ['180-day wait', '30-day stay', 'YourPetPass Travel Desk',
     'https://www.aphis.usda.gov/pet-travel/us-to-another-country-export/pet-travel-us-australia',
     'https://www.agriculture.gov.au/biosecurity-trade/cats-dogs/how-to-import/step-by-step-guides/category-3-step-by-step-guide-for-dogs',
     '/signup?from=pet-travel']) and 'Brandon Gravley' not in australia_guide,
     'Australia guide has scoped official sources, organizational attribution and a product link'),
])
checks.extend([
    ('June 16, 2027' in australia_guide and '"dateModified":"2026-12-18"' in australia_guide and
     'within 12 months of the original' in australia_guide,
     'Australia guide distinguishes laboratory wait and repeat-test validity'),
])
failed = [message for passed, message in checks if not passed]
for passed, message in checks:
    print(('PASS' if passed else 'FAIL') + ': ' + message)
if failed:
    raise SystemExit(f'{len(failed)} travel knowledge system check(s) failed')
print(f'Travel knowledge system audit passed: {len(checks)}/{len(checks)} checks')

