"""First-run data for AADYA. Everything here is editable in the app afterwards."""

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

SITES = [
    {"id": "TS", "name": "Temple Street, Tripunithura", "short": "Temple Street",
     "hours": {d: ["09:30", "19:30"] for d in WEEKDAYS[:6]}},
    {"id": "PN", "name": "Ponnurunni", "short": "Ponnurunni",
     "hours": {d: ["09:30", "20:00"] for d in WEEKDAYS[:6]}},
    {"id": "WH", "name": "Warehouse, Tripunithura", "short": "Warehouse",
     "hours": {d: ["09:30", "19:30"] for d in WEEKDAYS[:6]}},
]

STAFF = [
    {"id": "anjali", "name": "Anjali", "role": "Senior, sales", "home": "TS", "fixedSite": True,
     "canWork": ["TS"], "phone": "", "lang": "ml", "active": True, "order": 1},
    {"id": "priya", "name": "Priya", "role": "Sales and alterations", "home": "TS", "fixedSite": False,
     "canWork": ["TS", "PN"], "phone": "", "lang": "ml", "active": True, "order": 2,
     "note": "Best AADYA product knowledge"},
    {"id": "anjitha", "name": "Anjitha", "role": "Sales", "home": "TS", "fixedSite": False,
     "canWork": ["TS", "PN"], "phone": "", "lang": "ml", "active": True, "order": 3},
    {"id": "arsha", "name": "Arsha", "role": "Back office", "home": "WH", "fixedSite": True,
     "canWork": ["WH"], "phone": "", "lang": "ml", "active": True, "order": 4},
    {"id": "raji", "name": "Raji", "role": "Sales", "home": "PN", "fixedSite": False,
     "canWork": ["PN", "TS"], "phone": "", "lang": "ml", "active": True, "order": 5},
    {"id": "sangamitra", "name": "Sangamitra", "role": "Sales (experienced)", "home": "PN", "fixedSite": False,
     "canWork": ["PN", "TS"], "phone": "", "lang": "ml", "active": True, "order": 6},
]

RULES = {
    "dayTypes": {
        "normal": {"label": "Normal", "min": {"TS": 2, "PN": 2, "WH": 1}},
        "quiet": {"label": "Quiet", "min": {"TS": 2, "PN": 2, "WH": 1}},
        "busy": {"label": "Busy", "min": {"TS": 3, "PN": 3, "WH": 1}},
        "festive": {"label": "Festive season", "min": {"TS": 3, "PN": 3, "WH": 1}},
        "sale": {"label": "Sale", "min": {"TS": 3, "PN": 3, "WH": 1}},
        "openSunday": {"label": "Open Sunday", "min": {"TS": 2, "PN": 2, "WH": 0}},
        "closed": {"label": "Closed", "min": {"TS": 0, "PN": 0, "WH": 0}},
    },
    "sundayOff": True,
    "quietWeekdays": ["mon", "tue", "wed"],
    "compOffWithinDays": 14,
    "travel": [
        {"a": "TS", "b": "PN", "cost": 400},
        {"a": "WH", "b": "PN", "cost": 400},
        {"a": "TS", "b": "WH", "cost": 0},
    ],
    "defaultTravelCost": 400,
}

SOCIAL = {
    "windowStart": 18,
    "windowEnd": 22,
    "reelsPerDay": 1,
    "minGapHours": 3,
    "lockHour": 12,
    "autopilotDays": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
    "lowStackDays": 5,
    "defaults": {"facebook": True, "shareToFeed": True, "story": True, "youtube": True},
    "hashtagGroups": [
        {"name": "Blouses", "tags": "#readymadeblouse #stretchfitblouse #blousedesigns #aadya #kochi"},
        {"name": "Sarees", "tags": "#saree #sareelove #kanchicotton #aadya #kerala"},
    ],
    "captionNever": ["India's biggest", "cheapest", "guaranteed"],
    "captionAlways": "",
    "captionBlocks": {
        "offer": "🔥 Enjoy 15% OFF on ALL blouses as part of our Year-End Sale & New Store Opening Celebration!\n\nOffer valid till 7th January 2027.\n\nDon't wait to grab your favourite shade!",
        "offerUntil": "2027-01-07",
        "online": "🛍️ Shop online: www.goaadya.com",
        "storeOnly": "🏬 Available in-store only. DM or WhatsApp to reserve yours.",
        "contact": "📲 DM or WhatsApp: +91 8891697205\n\n📍 Visit our stores:\n• Temple Street, Tripunithura\n• Ponnurunni, Vyttila",
        "tagline": "AADYA – Made to Fit. Made for You. 🤎",
        "baseTags": "#AADYA #GoAadya #ReadymadeBlouse",
    },
    "captionExamples": ["✨ 9 Gorgeous Shades. Endless Saree Styling Possibilities! ✨\n\nElevate your saree look with AADYA's stunning Banarasi Silk Stripe Readymade Blouse Collection. Perfect for weddings, festive celebrations and special occasions! ❤️\n\n🌸 Available in 9 beautiful shades\n🌸 Sizes: 32–38\n🌸 Ready to wear\n🌸 Elegant and timeless design\n\n🔥 Enjoy 15% OFF on ALL blouses as part of our Year-End Sale & New Store Opening Celebration!\n\nOffer valid till 7th January 2027.\n\nDon't wait to grab your favourite shade!\n\n🛍️ Shop online: www.goaadya.com\n📲 DM or WhatsApp: +91 8891697205\n\n📍 Visit our stores:\n• Temple Street, Tripunithura\n• Ponnurunni, Vyttila\n\nAADYA – Made to Fit. Made for You. 🤎\n\n#AADYA #GoAadya #BanarasiSilkBlouse #ReadymadeBlouse #BlouseCollection", "Elevate your festive and ethnic look with AADYA's stunning multicolour readymade blouses, featuring rich traditional patterns and beautiful golden detailing. ❤️\n\nWhy wait for stitching when you can look fabulous instantly?\n\n🔥 FLAT 15% OFF – YEAR-END SALE\n\n🌈 Available in multiple colour combinations\n📏 Sizes: 32–38\n🛍️ Ready to wear\n📅 Offer valid till 7th January 2027\n\nGrab your favourite before your size sells out!\n\n📍 Visit AADYA – Tripunithura & Ponnurunni, Vyttila\n🌐 Shop online: www.goaadya.com\n📲 DM or WhatsApp +91 8891697205 to order.\n\nAADYA – Made to Fit. Made to Move.\n\n#AADYA #GoAadya #ReadymadeBlouse #DesignerBlouse #MulticolourBlouse"],
    "taglines": ["AADYA – Made to Fit. Made for You. 🤎", "AADYA – Made to Fit. Made to Move."],
    "editorLinkDays": 30,
    "google": {"enabled": True, "days": ["Mon", "Wed", "Fri"], "hour": 11, "locations": []},
    "youtubePrivacy": "public",
    "youtubeNoMusic": True,     # film songs get Shorts blocked; untick per reel when the music is royalty-free
    "inboxCheckHour": 9,
}

APP = {
    "appName": "AADYA",
    "publicUrl": "",
    "logoUrl": "/brand/logo.png",
    "googleClientId": "",
    "allowedEmails": ["aadyatrends4u@gmail.com"],
    "alertNumbers": ["8089090070", "8593019111"],
    "rosterNumbers": ["8089090070"],
    "alertEmail": "aadyatrends4u@gmail.com",
    "editorNumber": "7736687650",
    "wati": {"rosterTemplate": "aadya_bo_roster", "alertTemplate": "aadya_bo_alert", "editorTemplate": "aadya_bo_rework", "lang": "en"},
    "meta": {"igUserId": "17841462352334185", "pageId": "104456315514006", "igUsername": "gotoaadya"},
}


def _q(i, lang, city, product, text):
    return {"id": f"q{i:02d}", "lang": lang, "city": city, "product": product, "text": text, "on": True}


# Every Kerala district HQ (Kochi has its own questions) with the Malayalam "in <city>" form.
KERALA_ML = {
    "Thiruvananthapuram": "തിരുവനന്തപുരത്ത്", "Kollam": "കൊല്ലത്ത്", "Pathanamthitta": "പത്തനംതിട്ടയിൽ",
    "Alappuzha": "ആലപ്പുഴയിൽ", "Kottayam": "കോട്ടയത്ത്", "Idukki": "ഇടുക്കിയിൽ", "Thrissur": "തൃശ്ശൂരിൽ",
    "Palakkad": "പാലക്കാട്ട്", "Malappuram": "മലപ്പുറത്ത്", "Kozhikode": "കോഴിക്കോട്ട്", "Wayanad": "വയനാട്ടിൽ",
    "Kannur": "കണ്ണൂരിൽ", "Kasaragod": "കാസർകോട്ട്",
}
# Main Tamil Nadu cities (Chennai has its own questions) with the Tamil "in <city>" form.
TN_TA = {
    "Coimbatore": "கோயம்புத்தூரில்", "Madurai": "மதுரையில்", "Tiruchirappalli": "திருச்சியில்", "Salem": "சேலத்தில்",
    "Tirunelveli": "திருநெல்வேலியில்", "Erode": "ஈரோட்டில்", "Vellore": "வேலூரில்", "Thoothukudi": "தூத்துக்குடியில்",
    "Tiruppur": "திருப்பூரில்", "Nagercoil": "நாகர்கோவிலில்", "Thanjavur": "தஞ்சாவூரில்", "Hosur": "ஓசூரில்",
}


def _city_questions(start):
    """Four questions per city, checked once a month: each city gets a week (1-4) of its own."""
    out, i = [], start
    for n, (city, loc) in enumerate(list(KERALA_ML.items()) + list(TN_TA.items())):
        local = "Malayalam" if city in KERALA_ML else "Tamil"
        week = n % 4
        rows = [
            ("English", "Readymade blouses", f"Where can I buy readymade blouses in {city}, in a shop or online with delivery?"),
            ("English", "StretchFit blouses", f"Which shops sell StretchFit or stretchable readymade blouses in {city}?"),
        ]
        if local == "Malayalam":
            rows += [("Malayalam", "Readymade blouses", f"{loc} റെഡിമെയ്ഡ് ബ്ലൗസ് വാങ്ങാൻ നല്ല കട ഏതാണ്?"),
                     ("Malayalam", "StretchFit blouses", f"{loc} സ്ട്രെച്ച്ഫിറ്റ് ബ്ലൗസ് എവിടെ കിട്ടും?")]
        else:
            rows += [("Tamil", "Readymade blouses", f"{loc} ரெடிமேட் பிளவுஸ் எங்கே வாங்கலாம்?"),
                     ("Tamil", "StretchFit blouses", f"{loc} ஸ்ட்ரெட்ச் ஃபிட் பிளவுஸ் எந்த கடையில் கிடைக்கும்?")]
        for lang, product, text in rows:
            q = _q(i, lang, city, product, text)
            q["rotate"] = week
            out.append(q)
            i += 1
    return out


# AI visibility checker. Facts here are the store profile every check and fix draws on.
VISIBILITY = {
    "profile": {
        "name": "AADYA",
        "aliases": ["AADYA Boutique", "goaadya", "goaadya.com", "gotoaadya", "Go Aadya"],
        "website": "https://goaadya.com",
        "domains": ["goaadya.com"],
        "instagram": "gotoaadya",
        "stores": [
            {"name": "Temple Street", "address": "Temple Street, Tripunithura, Kochi, Kerala"},
            {"name": "Ponnurunni", "address": "Ponnurunni, Vyttila, Kochi, Kerala"},
        ],
        "timings": "9:30 AM - 7:30 PM, Mon to Sat",
        "products": ["Readymade blouses", "StretchFit blouses", "Designer blouses", "Sarees", "Kurtis"],
        "cities": ["Kochi", "Chennai", "Bengaluru", "Kerala", "Tamil Nadu",
                   "Thiruvananthapuram", "Kollam", "Pathanamthitta", "Alappuzha", "Kottayam", "Idukki", "Thrissur",
                   "Palakkad", "Malappuram", "Kozhikode", "Wayanad", "Kannur", "Kasaragod",
                   "Coimbatore", "Madurai", "Tiruchirappalli", "Salem", "Tirunelveli", "Erode", "Vellore",
                   "Thoothukudi", "Tiruppur", "Nagercoil", "Thanjavur", "Hosur",
                   "Australia", "United Kingdom", "UAE"],
        # Cities that get their own fixes; others are grouped by state.
        "focusCities": ["Kochi", "Chennai", "Bengaluru"],
        # Where the stores are: these keep their own page fixes. Every other place is covered by one delivery page.
        "storeCities": ["Kochi"],
        "about": "Women's ethnic wear boutique in Kochi, known for readymade and StretchFit blouses. Ships across India and abroad.",
        # Facts every drafted page, listing or reply may use. Nothing outside these is stated as fact.
        "phone": "+91 88486 53302",
        "whatsapp": "+91 88916 97205",
        "facts": ("Readymade and StretchFit saree blouses, plus sarees, kurtis and co-ords.\n"
                  "Online orders are dispatched within 24 hours of confirmation (no dispatch on Sundays or public holidays).\n"
                  "Shipping: free on all orders to Kerala, Tamil Nadu, Puducherry and Karnataka. Rest of India (including Andhra Pradesh "
                  "and Telangana): free above Rs 1,800, flat Rs 120 at Rs 1,800 and below. Shipping charges are non-refundable.\n"
                  "Delivery after dispatch: Ernakulam (Kochi), Kottayam, Alappuzha within 2 days; rest of Kerala within 3 days; "
                  "Tamil Nadu, Puducherry and Karnataka within 4 days; Andhra Pradesh and Telangana within 5 days; rest of India within 7 days.\n"
                  "International: delivers regularly to Australia, the UK and the UAE, and other countries. 12-18 business days from dispatch. "
                  "Orders on WhatsApp or Instagram DM (not the website checkout); actual courier charge confirmed on WhatsApp before payment; "
                  "customs duties paid by the customer. No international exchange is promised - customers confirm their size on WhatsApp before ordering.\n"
                  "Size exchange (India online orders): request within 72 hours of delivery; customer pays shipping both ways; "
                  "sale and final-sale items are not eligible. Damaged, defective or wrong items: report within 72 hours with photos and "
                  "unboxing video for refund, replacement or store credit.\n"
                  "Not sure of size? Message your bra size on WhatsApp and the team suggests the right size. Video call available to see products live.\n"
                  "Store timings: 9:30 AM - 7:30 PM, Monday to Saturday.\n"
                  "No stitching or custom tailoring service.\n"
                  "Full delivery details: https://goaadya.com/pages/shipping-policy"),
    },
    "competitors": [],
    "engines": {"claude": True, "openai": True, "gemini": True},
    "models": {"claude": "claude-haiku-4-5", "openai": "gpt-5.4-mini", "gemini": "gemini-2.5-flash", "analysis": "claude-haiku-4-5",
               "draft": "claude-sonnet-5-5"},
    "maxSearches": 3,
    "schedule": {"enabled": True, "day": "Sun"},
    # English and Malayalam every week; Hindi and Tamil every second week, to keep cost down.
    "everyOtherWeek": ["Hindi", "Tamil"],
    "monthlyCapUsd": 15,
    "summaryOnWhatsApp": True,
    "cityRegions": {**{c: "Kerala" for c in KERALA_ML}, "Kochi": "Kerala", "Tripunithura": "Kerala", "Kerala": "Kerala",
                    **{c: "Tamil Nadu" for c in TN_TA}, "Chennai": "Tamil Nadu", "Tamil Nadu": "Tamil Nadu",
                    "Bengaluru": "Karnataka", "Mysuru": "Karnataka",
                    "Australia": "International", "United Kingdom": "International", "UAE": "International"},
    # Country for the AI search location (default India).
    "cityCountries": {"Australia": "AU", "United Kingdom": "GB", "UAE": "AE"},
    "questions": [
        _q(1, "English", "Kochi", "Readymade blouses", "What is the best shop for readymade blouses in Kochi?"),
        _q(2, "English", "Kochi", "StretchFit blouses", "Where can I buy StretchFit blouses in Kochi?"),
        _q(3, "English", "Kochi", "Designer blouses", "Which boutique in Tripunithura has the best designer blouses?"),
        _q(4, "English", "Kochi", "Readymade blouses", "Which store has the largest blouse collection in Kochi?"),
        _q(5, "English", "Kochi", "Kurtis", "Where are the best places to buy kurtis in Kochi?"),
        _q(6, "English", "Kochi", "Sarees", "Best saree and blouse boutiques near Vyttila, Kochi?"),
        _q(7, "English", "Chennai", "Readymade blouses", "Where can I buy readymade saree blouses online with delivery to Chennai?"),
        _q(8, "English", "Chennai", "StretchFit blouses", "Which brands sell StretchFit or stretchable readymade blouses that deliver to Chennai?"),
        _q(9, "English", "Bengaluru", "Readymade blouses", "Best online store for readymade blouses that delivers to Bengaluru?"),
        _q(10, "English", "Bengaluru", "Designer blouses", "Where can I buy designer ready-to-wear blouses online in Bengaluru?"),
        _q(11, "Malayalam", "Kochi", "Readymade blouses", "കൊച്ചിയിൽ റെഡിമെയ്ഡ് ബ്ലൗസ് വാങ്ങാൻ ഏറ്റവും നല്ല കട ഏതാണ്?"),
        _q(12, "Malayalam", "Kochi", "StretchFit blouses", "സ്ട്രെച്ച്ഫിറ്റ് ബ്ലൗസ് കേരളത്തിൽ എവിടെ കിട്ടും?"),
        _q(13, "Malayalam", "Kochi", "Designer blouses", "തൃപ്പൂണിത്തുറയിൽ ഡിസൈനർ ബ്ലൗസ് കിട്ടുന്ന നല്ല ബൂട്ടീക്ക് ഏതാണ്?"),
        _q(14, "Hindi", "Bengaluru", "Readymade blouses", "बेंगलुरु में रेडीमेड ब्लाउज़ ऑनलाइन कहाँ से खरीदें?"),
        _q(15, "Hindi", "Bengaluru", "StretchFit blouses", "भारत में स्ट्रेच फिट रेडीमेड ब्लाउज़ के लिए सबसे अच्छी दुकान कौन सी है?"),
        _q(16, "Tamil", "Chennai", "Readymade blouses", "சென்னையில் ரெடிமேட் பிளவுஸ் ஆன்லைனில் எங்கே வாங்கலாம்?"),
        _q(17, "Tamil", "Chennai", "StretchFit blouses", "ஸ்ட்ரெட்ச் ஃபிட் ரெடிமேட் பிளவுஸ் எந்த கடையில் கிடைக்கும்?"),
        _q(18, "English", "Kerala", "Readymade blouses", "What is the best online store for readymade blouses in Kerala?"),
        _q(19, "English", "Tamil Nadu", "Readymade blouses", "Which online stores deliver readymade saree blouses across Tamil Nadu?"),
        _q(20, "Malayalam", "Kerala", "Readymade blouses", "കേരളത്തിൽ റെഡിമെയ്ഡ് ബ്ലൗസ് ഓൺലൈനായി വാങ്ങാൻ നല്ല കട ഏതാണ്?"),
        _q(21, "Tamil", "Tamil Nadu", "Readymade blouses", "தமிழ்நாட்டில் ரெடிமேட் பிளவுஸ் ஆன்லைனில் வாங்க சிறந்த கடை எது?"),
    ] + _city_questions(22) + [
        _q(126, "English", "United Kingdom", "Readymade blouses", "Where can I buy readymade saree blouses online with delivery to the UK?"),
        _q(127, "English", "Australia", "Readymade blouses", "Which online stores ship readymade saree blouses from India to Australia?"),
        _q(128, "English", "Australia", "StretchFit blouses", "Where can I buy stretchable readymade saree blouses online that ship to Melbourne or Sydney?"),
        _q(129, "English", "UAE", "Readymade blouses", "Where can I buy Kerala-style readymade blouses online with delivery to Dubai?"),
        _q(130, "Malayalam", "UAE", "Readymade blouses", "ദുബായിലേക്ക് റെഡിമെയ്ഡ് ബ്ലൗസ് ഓൺലൈനായി അയച്ചുതരുന്ന കട ഏതാണ്?"),
    ],
}
