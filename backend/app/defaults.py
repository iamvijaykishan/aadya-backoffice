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
