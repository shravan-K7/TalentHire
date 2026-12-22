import os
from collections import Counter
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Category,
    City,
    Country,
    CustomerProfile,
    District,
    State,
)

User = get_user_model()

DEMO_DOMAIN = "@demo.talenthire.in"

# Resolve categories by exact DB name (not hardcoded IDs)
REQUIRED_CATEGORY_NAMES = [
    "Live DJs & Producers",
    "Singers & Vocalists",
    "Dance Groups",
    "Orchestra Groups",
    "Magician",
    "Live Bands & Ensembles",
    "Anchors & Emcees",
    "Instrumentalist",
    "Folk Singer",
]

# Static expected categories mapping for reset command tests (no DB query at import time).
# IDs 1, 2, 3, 5, 6 align with migration 0005_seed_categories (leaving id=4 "Orchestra & Instrumental" intact).
EXPECTED_CATEGORIES = {
    1: "Singers & Vocalists",
    2: "Dance Groups",
    3: "Live DJs & Producers",
    5: "Anchors & Emcees",
    6: "Live Bands & Ensembles",
    9: "Orchestra Groups",
    10: "Magician",
    11: "Instrumentalist",
    12: "Folk Singer",
}

# Each artist's `service_coverage` maps state_name -> "__ALL__" or list[district_name]
DEMO_ARTISTS = [
    # --- KERALA (5): 1 DJ, 1 singer, 1 dance group, 1 live band, 1 folk singer ---
    {
        "username": "demo_v2_dj_arjun",
        "email": f"demo_v2_dj_arjun{DEMO_DOMAIN}",
        "first_name": "Arjun",
        "last_name": "Menon",
        "stage_name": "DJ Arjun Menon",
        "category_name": "Live DJs & Producers",
        "gender": "male",
        "phone": "+91 00000 00101",
        "starting_price": Decimal("24000.00"),
        "years_of_experience": 7,
        "performance_types": ["Live events", "Weddings", "Corporate events"],
        "state_name": "Kerala",
        "district_name": "Ernakulam",
        "city_name": "Kochi",
        "service_coverage": {
            "Kerala": "__ALL__",
            "Karnataka": ["Bengaluru Urban", "Mysuru"],
        },
        "portfolio_url": "https://soundcloud.com/demo-v2-dj-arjun",
        "bio": "Club, sangeet, and corporate event DJ blending EDM, Bollywood, and commercial house across Kerala and South Karnataka.",
        "additional_information": "Specializations: EDM, Bollywood, Commercial House. Equipment: Pioneer CDJ-3000 & DJM-A9.",
    },
    {
        "username": "demo_v2_singer_meera",
        "email": f"demo_v2_singer_meera{DEMO_DOMAIN}",
        "first_name": "Meera",
        "last_name": "Krishnan",
        "stage_name": "Meera Krishnan",
        "category_name": "Singers & Vocalists",
        "gender": "female",
        "phone": "+91 00000 00102",
        "starting_price": Decimal("18000.00"),
        "years_of_experience": 8,
        "performance_types": ["Solo performance", "Weddings", "Live events"],
        "state_name": "Kerala",
        "district_name": "Thiruvananthapuram",
        "city_name": "Thiruvananthapuram",
        "service_coverage": {
            "Kerala": ["Thiruvananthapuram", "Kollam", "Alappuzha", "Kottayam", "Ernakulam"],
            "Tamil Nadu": ["Kanniyakumari"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-meera-krishnan",
        "bio": "Playback-inspired and semi-classical vocalist performing Malayalam, Hindi, and Tamil repertoire for weddings and concerts.",
        "additional_information": "Specializations: Malayalam Playback, Semi-Classical, Acoustic. Languages: Malayalam, Hindi, English.",
    },
    {
        "username": "demo_v2_dance_pulse",
        "email": f"demo_v2_dance_pulse{DEMO_DOMAIN}",
        "first_name": "Kochi",
        "last_name": "UrbanCrew",
        "stage_name": "Kochi Urban Crew",
        "category_name": "Dance Groups",
        "gender": "other",
        "phone": "+91 00000 00103",
        "starting_price": Decimal("34000.00"),
        "years_of_experience": 6,
        "performance_types": ["Group performance", "Weddings", "Corporate events"],
        "state_name": "Kerala",
        "district_name": "Ernakulam",
        "city_name": "Edappally",
        "service_coverage": {
            "Kerala": ["Ernakulam", "Thrissur", "Kottayam", "Alappuzha", "Palakkad"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-kochi-urban-crew",
        "bio": "8-member contemporary, hip-hop, and commercial choreography crew delivering high-impact stage and sangeet productions.",
        "additional_information": "Group Size: 8 dancers. Styles: Hip-Hop, Contemporary, Commercial Bollywood.",
    },
    {
        # Artist A (exact prompt example)
        "username": "demo_v2_band_kaayal",
        "email": f"demo_v2_band_kaayal{DEMO_DOMAIN}",
        "first_name": "Kaayal",
        "last_name": "Collective",
        "stage_name": "Kaayal Rock Collective",
        "category_name": "Live Bands & Ensembles",
        "gender": "other",
        "phone": "+91 00000 00104",
        "starting_price": Decimal("48000.00"),
        "years_of_experience": 8,
        "performance_types": ["Group performance", "Festivals", "Live events"],
        "state_name": "Kerala",
        "district_name": "Kannur",
        "city_name": "Kannur",
        "service_coverage": {
            "Kerala": "__ALL__",
            "Karnataka": ["Dakshina Kannada", "Udupi", "Kodagu", "Mysuru"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-kaayal-rock",
        "bio": "5-piece Malayalam & Indian indie-rock band based in Kannur performing across all Kerala districts and coastal/southern Karnataka.",
        "additional_information": "Band Size: 5 (Vocals, Lead Guitar, Bass, Keys, Drums). Repertoire: Malayalam rock & fusion.",
    },
    {
        "username": "demo_v2_folk_raghavan",
        "email": f"demo_v2_folk_raghavan{DEMO_DOMAIN}",
        "first_name": "Raghavan",
        "last_name": "Kasaragod",
        "stage_name": "Raghavan Kasaragod",
        "category_name": "Folk Singer",
        "gender": "male",
        "phone": "+91 00000 00105",
        "starting_price": Decimal("14000.00"),
        "years_of_experience": 14,
        "performance_types": ["Solo performance", "Festivals", "Live events"],
        "state_name": "Kerala",
        "district_name": "Kasaragod",
        "city_name": "Kanhangad",
        "service_coverage": {
            "Kerala": ["Kasaragod", "Kannur", "Kozhikode", "Wayanad"],
            "Karnataka": ["Dakshina Kannada", "Kodagu"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-raghavan-folk",
        "bio": "Malayalam folk singer preserving traditional Nadan Pattu and North Kerala folk heritage for festivals and cultural gatherings.",
        "additional_information": "Specialization: Malayalam Folk (Nadan Pattu). Suitable for folk festivals & heritage weddings.",
    },
    # --- KARNATAKA (2): 1 DJ, 1 orchestra group ---
    {
        "username": "demo_v2_dj_zara",
        "email": f"demo_v2_dj_zara{DEMO_DOMAIN}",
        "first_name": "Zara",
        "last_name": "Siddiqui",
        "stage_name": "DJ Zara Beats",
        "category_name": "Live DJs & Producers",
        "gender": "female",
        "phone": "+91 00000 00106",
        "starting_price": Decimal("28000.00"),
        "years_of_experience": 6,
        "performance_types": ["Live events", "Festivals", "Private parties"],
        "state_name": "Karnataka",
        "district_name": "Bengaluru Urban",
        "city_name": "Bengaluru",
        "service_coverage": {
            "Karnataka": ["Bengaluru Urban", "Bengaluru Rural", "Mysuru", "Dakshina Kannada", "Udupi"],
            "Kerala": ["Ernakulam", "Kozhikode"],
        },
        "portfolio_url": "https://soundcloud.com/demo-v2-dj-zara",
        "bio": "Bengaluru-based electronic producer and open-format DJ known for melodic techno, Afro-house, and Bollywood mashups.",
        "additional_information": "Specializations: Electronic, Melodic Techno, Bollywood Mashups.",
    },
    {
        "username": "demo_v2_orch_mysuru",
        "email": f"demo_v2_orch_mysuru{DEMO_DOMAIN}",
        "first_name": "Mysuru",
        "last_name": "Philharmonic",
        "stage_name": "Mysuru Royal Orchestra",
        "category_name": "Orchestra Groups",
        "gender": "other",
        "phone": "+91 00000 00107",
        "starting_price": Decimal("46000.00"),
        "years_of_experience": 11,
        "performance_types": ["Group performance", "Weddings", "Festivals"],
        "state_name": "Karnataka",
        "district_name": "Mysuru",
        "city_name": "Mysuru",
        "service_coverage": {
            "Karnataka": "__ALL__",
            "Kerala": ["Kozhikode", "Wayanad"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-mysuru-orchestra",
        "bio": "10-piece orchestral ensemble featuring violins, flute, keyboard, guitar, and percussion across all Karnataka districts and Malabar.",
        "additional_information": "Group Size: 10 musicians. Repertoire: Classical fusion, film scores & retro symphonies.",
    },
    # --- TAMIL NADU (2): 1 singer, 1 anchor (male) ---
    {
        "username": "demo_v2_singer_karthik",
        "email": f"demo_v2_singer_karthik{DEMO_DOMAIN}",
        "first_name": "Karthik",
        "last_name": "Subramanian",
        "stage_name": "Karthik Subramanian",
        "category_name": "Singers & Vocalists",
        "gender": "male",
        "phone": "+91 00000 00108",
        "starting_price": Decimal("21000.00"),
        "years_of_experience": 9,
        "performance_types": ["Solo performance", "Live events", "Festivals"],
        "state_name": "Tamil Nadu",
        "district_name": "Chennai",
        "city_name": "Chennai",
        "service_coverage": {
            "Tamil Nadu": "__ALL__",
            "Karnataka": ["Bengaluru Urban"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-karthik-s",
        "bio": "Versatile Chennai stage vocalist performing Tamil, Hindi, and Malayalam concert medleys with full live presence.",
        "additional_information": "Specializations: Playback Stage Shows, Sufi & Acoustic Medleys.",
    },
    {
        "username": "demo_v2_anchor_aravind",
        "email": f"demo_v2_anchor_aravind{DEMO_DOMAIN}",
        "first_name": "Aravind",
        "last_name": "Sundar",
        "stage_name": "Aravind Sundar",
        "category_name": "Anchors & Emcees",
        "gender": "male",
        "phone": "+91 00000 00109",
        "starting_price": Decimal("16000.00"),
        "years_of_experience": 7,
        "performance_types": ["Solo performance", "Corporate events", "Weddings"],
        "state_name": "Tamil Nadu",
        "district_name": "Coimbatore",
        "city_name": "Coimbatore",
        "service_coverage": {
            "Tamil Nadu": ["Coimbatore", "Chennai", "Madurai", "Erode"],
            "Kerala": ["Palakkad", "Thrissur"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-aravind-emcee",
        "bio": "Trilingual stage anchor and corporate moderator fluent in Tamil, English, and Malayalam for summits and destination weddings.",
        "additional_information": "Languages: Tamil, English, Malayalam. Specializations: Corporate Galas & Sangeet Hosting.",
    },
    # --- MAHARASHTRA (2): 1 singer, 1 live band ---
    {
        "username": "demo_v2_singer_rohan",
        "email": f"demo_v2_singer_rohan{DEMO_DOMAIN}",
        "first_name": "Rohan",
        "last_name": "Deshmukh",
        "stage_name": "Rohan Deshmukh",
        "category_name": "Singers & Vocalists",
        "gender": "male",
        "phone": "+91 00000 00110",
        "starting_price": Decimal("22000.00"),
        "years_of_experience": 6,
        "performance_types": ["Solo performance", "Private parties", "Corporate events"],
        "state_name": "Maharashtra",
        "district_name": "Mumbai Suburban",
        "city_name": "Bandra",
        "service_coverage": {
            "Maharashtra": ["Mumbai Suburban", "Mumbai City", "Navi Mumbai / Thane", "Pune", "Nashik"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-rohan-deshmukh",
        "bio": "Mumbai unplugged vocalist delivering Bollywood romantic hits, indie pop, and acoustic sets for private and corporate evenings.",
        "additional_information": "Specializations: Bollywood Unplugged, Indie Pop. Self-accompanies on acoustic guitar.",
    },
    {
        "username": "demo_v2_band_sahyadri",
        "email": f"demo_v2_band_sahyadri{DEMO_DOMAIN}",
        "first_name": "Sahyadri",
        "last_name": "Echoes",
        "stage_name": "Sahyadri Echoes",
        "category_name": "Live Bands & Ensembles",
        "gender": "other",
        "phone": "+91 00000 00111",
        "starting_price": Decimal("44000.00"),
        "years_of_experience": 7,
        "performance_types": ["Group performance", "Weddings", "Festivals"],
        "state_name": "Maharashtra",
        "district_name": "Pune",
        "city_name": "Lonavala",
        "service_coverage": {
            "Maharashtra": ["Pune", "Mumbai Suburban", "Mumbai City", "Nashik", "Satara"],
            "Karnataka": ["Belagavi"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-sahyadri-echoes",
        "bio": "4-piece acoustic & pop-fusion band from Pune performing Hindi, Marathi, and English live sets for resort weddings and festivals.",
        "additional_information": "Band Size: 4 musicians (Vocals, Acoustic/Electric Guitar, Bass, Cajon/Drums).",
    },
    # --- MADHYA PRADESH (2): 1 orchestra group, 1 pianist (male) ---
    {
        "username": "demo_v2_orch_malwa",
        "email": f"demo_v2_orch_malwa{DEMO_DOMAIN}",
        "first_name": "Malwa",
        "last_name": "Symphony",
        "stage_name": "Malwa Harmony Orchestra",
        "category_name": "Orchestra Groups",
        "gender": "other",
        "phone": "+91 00000 00112",
        "starting_price": Decimal("38000.00"),
        "years_of_experience": 10,
        "performance_types": ["Group performance", "Weddings", "Corporate events"],
        "state_name": "Madhya Pradesh",
        "district_name": "Indore",
        "city_name": "Indore",
        "service_coverage": {
            "Madhya Pradesh": "__ALL__",
        },
        "portfolio_url": "https://youtube.com/@demo-v2-malwa-orchestra",
        "bio": "8-piece Indore orchestral ensemble uniting string quartet, keyboard, guitar, and tabla/cajon across Madhya Pradesh.",
        "additional_information": "Group Size: 8 musicians. Suitable for royal weddings, receptions & cultural galas.",
    },
    {
        "username": "demo_v2_piano_aditya",
        "email": f"demo_v2_piano_aditya{DEMO_DOMAIN}",
        "first_name": "Aditya",
        "last_name": "Joshi",
        "stage_name": "Aditya Joshi (Pianist)",
        "category_name": "Instrumentalist",
        "gender": "male",
        "phone": "+91 00000 00113",
        "starting_price": Decimal("16000.00"),
        "years_of_experience": 8,
        "performance_types": ["Solo performance", "Corporate events", "Weddings"],
        "state_name": "Madhya Pradesh",
        "district_name": "Bhopal",
        "city_name": "Bhopal",
        "service_coverage": {
            "Madhya Pradesh": ["Bhopal", "Indore", "Jabalpur", "Gwalior", "Ujjain"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-aditya-piano",
        "bio": "Solo Pianist specializing in Western classical, neoclassical, and ambient cocktail-hour piano performances.",
        "additional_information": "Instrument Specialization: Pianist (Western Classical & Contemporary). Brings Roland RD-2000.",
    },
    # --- ASSAM (1): 1 dance group ---
    {
        "username": "demo_v2_dance_brahmaputra",
        "email": f"demo_v2_dance_brahmaputra{DEMO_DOMAIN}",
        "first_name": "Brahmaputra",
        "last_name": "Rhythm",
        "stage_name": "Brahmaputra Rhythm Collective",
        "category_name": "Dance Groups",
        "gender": "other",
        "phone": "+91 00000 00114",
        "starting_price": Decimal("30000.00"),
        "years_of_experience": 9,
        "performance_types": ["Group performance", "Festivals", "Weddings"],
        "state_name": "Assam",
        "district_name": "Kamrup Metropolitan",
        "city_name": "Guwahati",
        "service_coverage": {
            "Assam": "__ALL__",
            "Meghalaya": ["East Khasi Hills", "Ri-Bhoi"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-brahmaputra-dance",
        "bio": "7-member Northeast dance troupe fusing Sattriya, Bihu folk choreography, and contemporary stage production.",
        "additional_information": "Group Size: 7 dancers. Suitable for cultural festivals, corporate galas & destination weddings.",
    },
    # --- MEGHALAYA (1): 1 female anchor (Artist B from prompt) ---
    {
        "username": "demo_v2_anchor_neha",
        "email": f"demo_v2_anchor_neha{DEMO_DOMAIN}",
        "first_name": "Neha",
        "last_name": "Lyngdoh",
        "stage_name": "Neha Lyngdoh",
        "category_name": "Anchors & Emcees",
        "gender": "female",
        "phone": "+91 00000 00115",
        "starting_price": Decimal("15000.00"),
        "years_of_experience": 6,
        "performance_types": ["Solo performance", "Corporate events", "Festivals"],
        "state_name": "Meghalaya",
        "district_name": "East Khasi Hills",
        "city_name": "Shillong",
        "service_coverage": {
            "Meghalaya": "__ALL__",
            "Assam": ["Kamrup Metropolitan", "Kamrup", "Dibrugarh"],
            "Arunachal Pradesh": ["Itanagar Capital Complex", "Papum Pare"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-neha-lyngdoh",
        "bio": "Shillong-based bilingual emcee hosting music festivals, corporate summits, and weddings across Meghalaya, Assam, and Arunachal Pradesh.",
        "additional_information": "Languages: English, Hindi, Khasi. Specializations: Festivals, Corporate Summits & Weddings.",
    },
    # --- DELHI (2): 1 magician, 1 female anchor ---
    {
        "username": "demo_v2_magic_vikram",
        "email": f"demo_v2_magic_vikram{DEMO_DOMAIN}",
        "first_name": "Vikram",
        "last_name": "Kapoor",
        "stage_name": "Vikram The Illusionist",
        "category_name": "Magician",
        "gender": "male",
        "phone": "+91 00000 00116",
        "starting_price": Decimal("19000.00"),
        "years_of_experience": 11,
        "performance_types": ["Solo performance", "Private parties", "Corporate events"],
        "state_name": "Delhi",
        "district_name": "Central Delhi",
        "city_name": "Connaught Place",
        "service_coverage": {
            "Delhi": "__ALL__",
        },
        "portfolio_url": "https://youtube.com/@demo-v2-vikram-magic",
        "bio": "Delhi stage magician and mentalist offering grand illusions, close-up sleight of hand, and interactive family entertainment.",
        "additional_information": "Specializations: Stage Magic, Close-Up Magic, Audience Interaction. Suitable for family & corporate events.",
    },
    {
        "username": "demo_v2_anchor_radhika",
        "email": f"demo_v2_anchor_radhika{DEMO_DOMAIN}",
        "first_name": "Radhika",
        "last_name": "Malhotra",
        "stage_name": "Radhika Malhotra",
        "category_name": "Anchors & Emcees",
        "gender": "female",
        "phone": "+91 00000 00117",
        "starting_price": Decimal("18000.00"),
        "years_of_experience": 7,
        "performance_types": ["Solo performance", "Corporate events", "Weddings"],
        "state_name": "Delhi",
        "district_name": "New Delhi",
        "city_name": "New Delhi",
        "service_coverage": {
            "Delhi": ["New Delhi", "Central Delhi", "South Delhi", "South West Delhi", "West Delhi"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-radhika-emcee",
        "bio": "New Delhi corporate anchor and luxury wedding host fluent in English and Hindi with 250+ stage productions.",
        "additional_information": "Languages: English, Hindi. Specializations: Award Nights, Panel Moderation & Luxury Weddings.",
    },
    # --- ARUNACHAL PRADESH (1): 1 female pianist ---
    {
        "username": "demo_v2_piano_tashi",
        "email": f"demo_v2_piano_tashi{DEMO_DOMAIN}",
        "first_name": "Tashi",
        "last_name": "Dorjee",
        "stage_name": "Tashi Dorjee (Pianist)",
        "category_name": "Instrumentalist",
        "gender": "female",
        "phone": "+91 00000 00118",
        "starting_price": Decimal("15000.00"),
        "years_of_experience": 6,
        "performance_types": ["Solo performance", "Private parties", "Weddings"],
        "state_name": "Arunachal Pradesh",
        "district_name": "Itanagar Capital Complex",
        "city_name": "Itanagar",
        "service_coverage": {
            "Arunachal Pradesh": ["Itanagar Capital Complex", "Papum Pare", "Tawang"],
            "Assam": ["Kamrup Metropolitan", "Dibrugarh"],
        },
        "portfolio_url": "https://youtube.com/@demo-v2-tashi-piano",
        "bio": "Solo Pianist from Itanagar blending contemporary film arrangements, jazz harmonies, and acoustic fusion across Arunachal and Assam.",
        "additional_information": "Instrument Specialization: Pianist (Film Music, Jazz & Acoustic Fusion).",
    },
]


class Command(BaseCommand):
    help = (
        "Idempotently seed 18 multi-state demo Artist accounts across 9 Indian states "
        "without modifying existing customer or admin accounts."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate all 18 artist specs & DB master data and preview coverage without writing.",
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Create/update the 18 demo artists and their ArtistServiceDistrict coverage transactionally.",
        )

    def _validate_environment(self):
        env_name = (os.getenv("DJANGO_ENV") or os.getenv("ENVIRONMENT") or "").strip().lower()
        if env_name in ("production", "prod"):
            raise CommandError("Refusing to seed demo accounts in a production environment.")
        if not getattr(settings, "DEBUG", False):
            raise CommandError("Refusing to seed demo accounts when DEBUG=False.")

    def _resolve_master_data(self):
        # 1. Categories by exact name
        categories_by_name = {}
        for cname in REQUIRED_CATEGORY_NAMES:
            cat = Category.objects.filter(name__iexact=cname).first()
            if not cat:
                raise CommandError(f"Required Category '{cname}' does not exist in the database.")
            categories_by_name[cname] = cat

        # 2. Country India
        india = Country.objects.filter(code__iexact="IN").first()
        if not india:
            raise CommandError("Country 'India' (code='IN') does not exist in the database.")

        # 3. Collect every referenced State, District, and City across all 18 artists
        needed_states = set()
        for a in DEMO_ARTISTS:
            needed_states.add(a["state_name"])
            needed_states.update(a["service_coverage"].keys())

        states_by_name = {}
        districts_by_state = {}
        for s_name in sorted(needed_states):
            st = State.objects.filter(country=india, name__iexact=s_name).first()
            if not st:
                raise CommandError(f"Required State '{s_name}' under India does not exist in the database.")
            states_by_name[s_name] = st
            d_qs = District.objects.filter(state=st).order_by("name")
            districts_by_state[s_name] = {d.name.lower(): d for d in d_qs}
            if not districts_by_state[s_name]:
                raise CommandError(f"State '{s_name}' has no District records in the database.")

        # 4. Resolve each artist's base district/city and service district objects
        resolved = []
        for a in DEMO_ARTISTS:
            base_state = states_by_name[a["state_name"]]
            base_dist = districts_by_state[a["state_name"]].get(a["district_name"].lower())
            if not base_dist:
                raise CommandError(
                    f"Base District '{a['district_name']}' under State '{a['state_name']}' does not exist."
                )
            base_city = City.objects.filter(
                district=base_dist, state=base_state, name__iexact=a["city_name"]
            ).first()
            if not base_city:
                raise CommandError(
                    f"Base City '{a['city_name']}' under '{base_dist.name}, {base_state.name}' does not exist."
                )

            service_objs = {}
            coverage_summary = {}
            for cov_state_name, cov_spec in a["service_coverage"].items():
                all_in_state = districts_by_state[cov_state_name]
                if cov_spec == "__ALL__":
                    chosen = list(all_in_state.values())
                    coverage_summary[cov_state_name] = f"ALL ({len(chosen)} districts)"
                else:
                    chosen = []
                    for d_name in cov_spec:
                        d_obj = all_in_state.get(d_name.lower())
                        if not d_obj:
                            raise CommandError(
                                f"Service District '{d_name}' under '{cov_state_name}' "
                                f"(for @{a['username']}) does not exist in the database."
                            )
                        chosen.append(d_obj)
                    coverage_summary[cov_state_name] = f"{len(chosen)} selected ({', '.join(d.name for d in chosen)})"

                for d_obj in chosen:
                    service_objs[d_obj.id] = d_obj

            # Ensure base district is always included
            service_objs[base_dist.id] = base_dist

            resolved.append({
                "spec": a,
                "category": categories_by_name[a["category_name"]],
                "country": india,
                "state": base_state,
                "district": base_dist,
                "city": base_city,
                "service_districts": list(service_objs.values()),
                "coverage_summary": coverage_summary,
            })

        return resolved

    def _upsert_demo_user(self, spec, raw_password):
        existing = User.objects.filter(username=spec["username"]).first()
        if existing:
            if existing.is_staff or existing.is_superuser or not existing.email.endswith(DEMO_DOMAIN):
                raise CommandError(
                    f"Refusing to overwrite non-demo/admin user '{spec['username']}'."
                )
            existing.email = spec["email"]
            existing.first_name = spec["first_name"]
            existing.last_name = spec["last_name"]
            existing.is_active = True
            existing.set_password(raw_password)
            existing.save()
            return existing, False

        user = User.objects.create_user(
            username=spec["username"],
            email=spec["email"],
            password=raw_password,
            first_name=spec["first_name"],
            last_name=spec["last_name"],
        )
        return user, True

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        confirm = options["confirm"]

        if not dry_run and not confirm:
            raise CommandError("Specify --dry-run to preview or --confirm to execute seeding.")
        if dry_run and confirm:
            raise CommandError("Use either --dry-run or --confirm, not both.")

        self._validate_environment()
        resolved = self._resolve_master_data()

        existing_customers = list(
            CustomerProfile.objects.select_related("user").order_by("id")
        )

        self.stdout.write(
            self.style.NOTICE(
                f"Validated {len(resolved)} demo artist specs against DB categories and location master data."
            )
        )

        self.stdout.write(f"\n=== Proposed Demo Artists ({len(resolved)}) ===")
        state_counts = Counter()
        category_counts = Counter()
        for idx, item in enumerate(resolved, start=1):
            a = item["spec"]
            state_counts[item["state"].name] += 1
            category_counts[item["category"].name] += 1
            cov_parts = [f"{s}: {desc}" for s, desc in item["coverage_summary"].items()]
            self.stdout.write(
                f"  {idx:02d}. {a['stage_name']} (@{a['username']}) | "
                f"Cat={item['category'].name} (ID={item['category'].id}) | Gender={a['gender']} | "
                f"Base={item['city'].name}, {item['district'].name}, {item['state'].name} | "
                f"TotalServiceDistricts={len(item['service_districts'])} [{'; '.join(cov_parts)}]"
            )

        self.stdout.write("\n=== Base-State Distribution ===")
        for s_name, cnt in state_counts.items():
            self.stdout.write(f"  - {s_name}: {cnt}")

        self.stdout.write("\n=== Category Distribution ===")
        for c_name, cnt in category_counts.items():
            self.stdout.write(f"  - {c_name}: {cnt}")

        self.stdout.write(f"\n=== Existing Customers Preserved Untouched ({len(existing_customers)}) ===")
        for cp in existing_customers:
            self.stdout.write(f"  - @{cp.user.username} ({cp.user.email}) | {cp.location}")

        if dry_run:
            self.stdout.write(
                self.style.WARNING("\nDRY RUN COMPLETE: No accounts, profiles, or service districts were modified.")
            )
            return

        demo_password = (os.getenv("TALENTHIRE_DEMO_PASSWORD") or "").strip()
        if len(demo_password) < 8:
            raise CommandError(
                "TALENTHIRE_DEMO_PASSWORD environment variable (>= 8 chars) must be set before running --confirm."
            )

        created = 0
        updated = 0
        skipped = 0
        failed = 0

        with transaction.atomic():
            for item in resolved:
                a = item["spec"]
                user, user_created = self._upsert_demo_user(a, demo_password)
                location_str = f"{item['city'].name}, {item['district'].name}, {item['state'].name}"

                artist, prof_created = ArtistProfile.objects.update_or_create(
                    user=user,
                    defaults={
                        "category": item["category"],
                        "stage_name": a["stage_name"],
                        "gender": a["gender"],
                        "bio": a["bio"],
                        "location": location_str,
                        "country": item["country"],
                        "state": item["state"],
                        "district": item["district"],
                        "city": item["city"],
                        "phone": a["phone"],
                        "years_of_experience": a["years_of_experience"],
                        "performance_types": a["performance_types"],
                        "travel_availability": "city",
                        "portfolio_url": a["portfolio_url"],
                        "additional_information": a["additional_information"],
                        "starting_price": a["starting_price"],
                        "is_verified": True,
                        "is_active": True,
                    },
                )

                desired_ids = {d.id for d in item["service_districts"]}
                ArtistServiceDistrict.objects.filter(artist=artist).exclude(
                    district_id__in=desired_ids
                ).delete()
                existing_sd_ids = set(
                    ArtistServiceDistrict.objects.filter(artist=artist).values_list("district_id", flat=True)
                )
                for did in sorted(desired_ids - existing_sd_ids):
                    ArtistServiceDistrict.objects.create(artist=artist, district_id=did)

                if user_created or prof_created:
                    created += 1
                else:
                    updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"\nSEEDING COMPLETE: created={created}, updated={updated}, skipped={skipped}, failed={failed}. "
                f"Customers preserved={len(existing_customers)}."
            )
        )
