"""Plant knowledge for the AI Doctor.

Two layers, both hand-written so the answer is right even when no model is
reachable:

* RULES answer a topic (yellowing, watering, pests, repotting...). Each rule
  carries its own text in English and Arabic.
* PLANTS recognise the common houseplants sold in Egypt by name and add the
  detail that changes the advice: how often that plant drinks, what light it
  wants, and the one thing people get wrong with it.

Nothing here is generated. When the model is unavailable this is what answers,
so it has to be honest on its own.
"""

from __future__ import annotations

# --- plants ---------------------------------------------------------------
# Aliases are matched case-insensitively as substrings. Arabic aliases include
# the bare name and the common definite form.
PLANTS: dict[str, dict] = {
    "lady_palm": {
        "en": ["lady palm", "rhapis", "rhapis excelsa", "fan palm"],
        "ar": ["نخيل رابيس", "نخيل السيدة", "الرابيس"],
        # Water: Clemson HGIC indoor palms, "Water thoroughly when the surface of the soil dries, and discard the water in the saucer." Brown leaves: same page, "Browning of leaves can also be caused by dry air and/or lack of water."
        "note_en": "Lady palm is the palm that copes with dim rooms. Water it thoroughly when the surface of the soil dries, and pour off any water left in the saucer; browning leaves indoors usually mean dry air or too little water.",
        "note_ar": "الليدي بالم هي النخلة اللي بتتحمل الأوض المعتمة. اسقيها كويس لما سطح التربة ينشف، واكب أي مية فاضلة في الطبق، ولو الورق بقى بني جوه فده غالباً هوا ناشف أو مية قليلة.",
        "light_en": "low to bright indirect light; the best palm for a shaded room",
        "light_ar": "من الإضاءة المنخفضة إلى الساطعة غير المباشرة، وأفضل نخيل لغرفة قليلة الضوء",
        "soil_en": "loam, well drained",
        "soil_ar": "تربة طميية جيدة الصرف",
        "size_en": "to 2.5-4 m where it grows freely; smaller in a pot",
        "size_ar": "تصل إلى ما بين مترين ونصف وأربعة أمتار إذا نمت بحرية، وأقل في أصيص",
    },
    "monstera": {
        "en": ["monstera", "monstera deliciosa", "swiss cheese plant", "split leaf"],
        "ar": ["مونستيرا", "المونستيرا", "مونستيرة"],
        # Water: Clemson HGIC (philodendron/pothos/monstera), "Monsteras can be grown like a tree philodendron" and "Water frequently enough to keep the soil evenly moist, but not soggy."
        "note_en": "Monstera can be grown like a tree philodendron: keep the soil evenly moist but never soggy, and never let it stand in water.",
        "note_ar": "المونستيرا بتتزرع زي الفيلودندرون: خلي التربة رطبة بالتساوي بس مش غرقانة، ومتسيبهاش قاعدة في مية.",
        "light_en": "bright indirect light; direct midday sun burns the leaves",
        "light_ar": "ضوء ساطع غير مباشر، والشمس المباشرة وقت الظهيرة تحرق الأوراق",
        "soil_en": "loam-based compost, moist but well drained",
        "soil_ar": "كمبوست طميي رطب لكنه جيد الصرف",
        "size_en": "to 4-8 m where it can climb; much smaller in a pot",
        "size_ar": "تصل إلى ما بين أربعة وثمانية أمتار إذا تسلقت، وأقل بكثير في أصيص",
    },
    "pothos": {
        "en": ["pothos", "devil's ivy", "money plant", "golden pothos"],
        "ar": ["بوتس", "البوتس", "لبلاب"],
        # Water: Clemson HGIC, "Soil should be allowed to dry between each watering."
        "note_en": "Pothos forgives missed waterings. Let the soil dry between waterings, then water thoroughly so the water reaches all the roots.",
        "note_ar": "البوتس بيتحمل لو فاتتك سقية. سيب التربة تنشف بين السقية والتانية، ولما تسقي اسقي كويس لحد ما المية توصل لكل الجذور.",
        "light_en": "low to bright indirect light; variegation fades in deep shade",
        "light_ar": "من الإضاءة المنخفضة إلى الساطعة غير المباشرة، والتبرقش يبهت في الظل العميق",
        "soil_en": "loam-based compost, moist but well drained",
        "soil_ar": "كمبوست طميي رطب لكنه جيد الصرف",
        "size_en": "to 4-8 m where it can climb; much smaller in a pot",
        "size_ar": "تصل إلى ما بين أربعة وثمانية أمتار إذا تسلقت، وأقل بكثير في أصيص",
    },
    "snake_plant": {
        "en": ["snake plant", "sansevieria", "sansevieria trifasciata", "mother in law"],
        "ar": ["سانسيفيريا", "السانسيفيريا", "نبات الأفعى", "جلد النمر"],
        # Water: RHS sansevieria guide, "let the compost dry out between waterings", "Push your finger into the compost to check, rather than watering routinely", "Pour away any water that drains into the saucer", "In winter ... they barely need any water".
        "note_en": "Snake plant rots from kindness: let the compost dry out between waterings, check it with a finger rather than on a schedule, and pour away any water in the saucer. In winter it barely needs any.",
        "note_ar": "السانسيفيريا بتتعفن من كتر الري: سيب التربة تنشف بين السقية والتانية، واتأكد بإيدك مش بالمعاد، واكب أي مية في الطبق. وفي الشتا بالعافية عليها.",
        "light_en": "tolerates low light, grows best in bright indirect light",
        "light_ar": "تتحمل الإضاءة المنخفضة، وأفضل نمو في ضوء ساطع غير مباشر",
        "soil_en": "loam and sand, well drained",
        "soil_ar": "تربة طميية ورملية جيدة الصرف",
        "size_en": "1-1.5 m tall, 0.1-0.5 m across",
        "size_ar": "بين متر ومتر ونصف طولاً، وبين 10 و50 سم عرضاً",
    },
    "zz": {
        "en": ["zz plant", "zamioculcas", "zanzibar gem", "zz"],
        "ar": ["زاميا", "الزاميا", "zz"],
        # Water: Clemson HGIC, "Water 1-2 times a month, only after the potting medium has completely dried."
        "note_en": "ZZ stores water in its rhizomes. Water once or twice a month, and only after the potting mix has dried out completely; soggy soil is the only real way to kill it.",
        "note_ar": "الزاميا بتخزن المية في الريزومات بتاعتها. اسقيها مرة أو مرتين في الشهر، وبعد ما التربة تنشف خالص، والتربة الغرقانة هي الطريقة الوحيدة الحقيقية إنك تقتلها.",
        "light_en": "low to bright indirect light",
        "light_ar": "من الإضاءة المنخفضة إلى الساطعة غير المباشرة",
        "soil_en": "loam and sand, well drained",
        "soil_ar": "تربة طميية ورملية جيدة الصرف",
        "size_en": "0.5-1 m tall and wide",
        "size_ar": "بين نصف متر ومتر طولاً وعرضاً",
    },
    "peace_lily": {
        "en": ["peace lily", "spathiphyllum"],
        "ar": ["زنبق السلام", "سباثيفيلوم", "الزنبق الأبيض"],
        # Water: Clemson HGIC, "Soil should be kept moist but not soggy and allowed to dry out slightly between waterings."
        "note_en": "Peace lily wants soil kept moist but not soggy, allowed to dry out slightly between waterings. Use room temperature water, and never let it sit in a saucer of excess water.",
        "note_ar": "زنبق السلام عايز تربة رطبة على طول بس مش غرقانة، وتنشف شوية بين السقية والتانية. اسقي بمية بحرارة الغرفة ومتسيبهوش قاعد في طبق فيه مية زيادة.",
        "light_en": "medium indirect light; direct sun scorches the leaves",
        "light_ar": "ضوء غير مباشر متوسط، والشمس المباشرة تحرق الأوراق",
        "soil_en": "loam and sand, moist but well drained",
        "soil_ar": "تربة طميية ورملية رطبة قليلاً وجيدة الصرف",
        "size_en": "0.1-0.5 m tall and wide",
        "size_ar": "بين 10 و50 سم طولاً وعرضاً",
    },
    "fiddle_leaf": {
        "en": ["fiddle leaf", "fiddle fig", "lyrata", "fiddle leaf fig"],
        "ar": ["فيكس ليراتا", "الفيكس ليراتا", "فيكس"],
        # Water: RHS ornamental figs guide, "dry out slightly between waterings" and "In winter, keep the compost only just moist".
        "note_en": "Fiddle leaf fig hates change: fixed spot, no draughts. Let the compost dry out slightly between waterings, and in winter keep it only just moist; it drops leaves after moves and cold air.",
        "note_ar": "الفيكس ليراتا بيكره التغيير: مكان ثابت وبعيد عن تيارات الهوا. سيب التربة تنشف شوية بين السقية والتانية، وفي الشتا خليها رطبة بالعافية، وبيرمي أوراقه بعد النقل والهوا البارد.",
        "light_en": "bright indirect light near a window",
        "light_ar": "ضوء ساطع غير مباشر قرب نافذة",
        "soil_en": "loam-based compost, moist but well drained",
        "soil_ar": "كمبوست طميي رطب لكنه جيد الصرف",
        "size_en": "to 4-8 m where it can grow freely; much smaller in a pot",
        "size_ar": "تصل إلى ما بين أربعة وثمانية أمتار إذا نمت بحرية، وأقل بكثير في أصيص",
    },
    "aloe": {
        "en": ["aloe", "aloe vera", "aloe barbadensis"],
        "ar": ["ألوفيرا", "الصبار الطبي", "ألوة"],
        # Water: RHS Aloe vera profile, "Water moderately when in growth, very sparingly when dormant in winter."
        "note_en": "Aloe is a succulent: water it moderately while it is growing and very sparingly in winter, letting the compost dry between waterings.",
        "note_ar": "الألوفيرا من العصاريات: اسقيها باعتدال وهي بتنمو، وبالراحة جداً في الشتا، وسيب التربة تنشف بين السقية والتانية.",
        "light_en": "several hours of direct sun, acclimatise slowly",
        "light_ar": "عدة ساعات من الشمس المباشرة مع تعريض تدريجي",
        "soil_en": "loam, sharply drained",
        "soil_ar": "تربة طميية سريعة الصرف",
        "size_en": "0.5-1 m tall and wide",
        "size_ar": "بين نصف متر ومتر طولاً وعرضاً",
    },
    "cactus": {
        "en": ["cactus", "cacti", "succulent", "golden barrel cactus"],
        "ar": ["صبّار", "صبار", "الصبار", "عصاريات"],
        # Water: Clemson HGIC, "Water them as any other houseplant that prefers to dry slightly between waterings."
        "note_en": "Cacti and succulents want fast-draining soil and direct sun, and water like any houseplant that prefers to dry out slightly between waterings.",
        "note_ar": "الصبار والعصاريات عايزين تربة سريعة التصريف وشمس، واسقيهم زي أي نبات بيحب ينشف شوية بين السقية والتانية.",
        "light_en": "direct sun for several hours a day",
        "light_ar": "شمس مباشرة عدة ساعات يومياً",
        "soil_en": "loam and sand, sharply drained",
        "soil_ar": "تربة طميية ورملية سريعة الصرف",
        "size_en": "0.1-0.5 m tall, 0.5-1 m across",
        "size_ar": "بين 10 و50 سم طولاً، وبين نصف متر ومتر عرضاً",
    },
    "basil": {
        "en": ["basil", "mint", "parsley", "coriander", "herb"],
        "ar": ["ريحان", "نعناع", "بقدونس", "كزبرة", "أعشاب"],
        "note_en": "Herbs in Egypt dry out fast in summer: check the soil daily and water when the surface is dry. Pinch the tips to keep them bushy.",
        "note_ar": "الأعشاب في مصر تجف سريعاً صيفاً: افحص التربة يومياً واسقِ عندما يجف السطح، واقطف القمم لتبقى كثيفة.",
        "light_en": "4-6 hours of sun, morning sun is best in summer",
        "light_ar": "4 إلى 6 ساعات شمس، وشمس الصباح أفضل في الصيف",
    },
    "rose": {
        "en": ["rose", "roses", "iceberg rose", "iceberg"],
        "ar": ["ورد", "الورد", "جوري"],
        # Water: RHS roses guide, "new roses should be watered regularly, especially in summer", "in hot, dry spells ... they may need additional water", "direct the flow onto the soil around the base of the plant, avoiding the foliage and flowers. This helps to deter fungal diseases".
        "note_en": "Roses want sun and good airflow. Water regularly while they are growing, more in hot dry spells, and direct the water at the soil around the base rather than the leaves, which helps keep fungal diseases away.",
        "note_ar": "الورد عايز شمس وهوا يتحرك. اسقي بانتظام وهو بينمو، وأكتر في الحر والنشف، ووجّه المية للتربة حوالين القاعدة مش على الورق، وده بيساعد إن الأمراض الفطرية تبعده.",
        "light_en": "at least 6 hours of direct sun",
        "light_ar": "6 ساعات شمس مباشرة على الأقل",
        "soil_en": "any garden soil that drains, moist but well drained",
        "soil_ar": "أي تربة حديقة جيدة الصرف، رطبة قليلاً",
        "size_en": "0.5-1 m tall and wide",
        "size_ar": "بين نصف متر ومتر طولاً وعرضاً",
    },
    "calathea": {
        "en": ["calathea", "prayer plant", "maranta", "calathea orbifolia"],
        "ar": ["كالاثيا", "الكالاثيا", "نبات الصلاة"],
        # Water: RHS calathea guide, "Keep the compost evenly moist during the growing season", "In autumn and winter, allow the surface of the compost to dry out before rewetting", "calatheas will tolerate tap water if it has been left to stand for at least 24 hours beforehand".
        "note_en": "Calathea wants the compost evenly moist, and in autumn and winter the surface left to dry a little before watering again. Tap water is fine if it has stood for a day so the chlorine goes.",
        "note_ar": "الكالاتيا عايزة التربة رطبة بالتساوي، وفي الخريف والشتا سيب السطح ينشف شوية قبل السقية الجاية. مية الحنفية ماشية لو سبتها يوم كامل قبل ما تسقي عشان الكلور يطير.",
        "light_en": "medium indirect light, no direct sun",
        "light_ar": "ضوء غير مباشر متوسط بلا شمس مباشرة",
        "soil_en": "loam, moist but well drained",
        "soil_ar": "تربة طميية رطبة قليلاً وجيدة الصرف",
        "size_en": "0.5-1 m tall and wide",
        "size_ar": "بين نصف متر ومتر طولاً وعرضاً",
    },
    "dracaena": {
        "en": ["dracaena", "corn plant", "lucky bamboo", "dracaena marginata"],
        "ar": ["دراسينا", "الدراسينا", "بامبو", "البامبو"],
        # Water: Clemson HGIC dracaena, "Wait until the soil surface is dry to the touch, then water them thoroughly." Fluoride: same page, "Dracaena is very sensitive to fluoride."
        "note_en": "Dracaena wants the soil surface dry to the touch before the next watering, then a thorough one. It is also very sensitive to fluoride, which scorches leaf tips.",
        "note_ar": "الدريسينيا عايزة سطح التربة ينشف للمس قبل السقية الجاية، وبعدها اسقيها كويس. وهي كمان حساسة جداً للفلورايد، وده بيحرق أطراف الورق.",
        "light_en": "medium indirect light",
        "light_ar": "ضوء غير مباشر متوسط",
        "soil_en": "loam, well drained",
        "soil_ar": "تربة طميية جيدة الصرف",
        "size_en": "to 2.5-4 m where it grows freely; smaller in a pot",
        "size_ar": "تصل إلى ما بين مترين ونصف وأربعة أمتار إذا نمت بحرية، وأقل في أصيص",
    },
    "palm": {
        "en": ["areca", "palm", "parlour palm", "areca palm"],
        "ar": ["نخيل", "أريكا", "النخيل", "نخيل الزينة"],
        # Water: Clemson HGIC indoor palms, "Water thoroughly when the surface of the soil dries, and discard the water in the saucer." Brown leaves: same page, "Browning of leaves can also be caused by dry air and/or lack of water."
        "note_en": "Indoor palms want a thorough watering once the surface of the soil dries, with any water left in the saucer poured off. Brown leaves indoors usually mean dry air or too little water.",
        "note_ar": "النخل الداخلي عايز سقية كويسة لما سطح التربة ينشف، وبعدها اكب أي مية فاضلة في الطبق. ولو الورق بقى بني جوه البيت فده غالباً هوا ناشف أو مية قليلة.",
        "light_en": "bright indirect light",
        "light_ar": "ضوء ساطع غير مباشر",
        "soil_en": "loam, well drained",
        "soil_ar": "تربة طميية جيدة الصرف",
        "size_en": "to 4-8 m where it grows freely; smaller in a pot",
        "size_ar": "تصل إلى ما بين أربعة وثمانية أمتار إذا نمت بحرية، وأقل في أصيص",
    },
    "spider_plant": {
        "en": ["spider plant", "chlorophytum"],
        "ar": ["كلوروفيتوم", "نبات العنكبوت"],
        # Water: Clemson HGIC, "Spider plants should be allowed to dry out briefly between waterings."
        "note_en": "Spider plant is forgiving: let it dry out briefly between waterings, and it will tell you when it wants more light by losing its stripes.",
        "note_ar": "الكلوروفيتوم متسامح: سيبه ينشف شوية بين السقية والتانية، وهو هيقولك لما يحتاج ضوء أكتر بفقدان خطوطه.",
        "light_en": "bright indirect light",
        "light_ar": "ضوء ساطع غير مباشر",
        "soil_en": "loam and sand, well drained",
        "soil_ar": "تربة طميية ورملية جيدة الصرف",
        "size_en": "0.1-0.5 m tall and wide",
        "size_ar": "بين 10 و50 سم طولاً وعرضاً",
    },
    "philodendron": {
        "en": ["philodendron", "pothos golden", "heartleaf philodendron"],
        "ar": ["فيلودندرون", "الفيلودندرون"],
        # Water: Clemson HGIC, "Water frequently enough to keep the soil evenly moist, but not soggy."
        "note_en": "Philodendron likes soil kept evenly moist but never soggy, and a moss pole to climb.",
        "note_ar": "الفلودندرون عايز تربة رطبة بالتساوي بس مش غرقانة، وعمود موس يتسلقه.",
        "light_en": "bright indirect light",
        "light_ar": "ضوء ساطع غير مباشر",
        "soil_en": "loam, moist but well drained",
        "soil_ar": "تربة طميية رطبة قليلاً وجيدة الصرف",
        "size_en": "to 1.5-2.5 m where it can climb",
        "size_ar": "تصل إلى ما بين متر ونصف ومترين ونصف إذا تسلقت",
    },
}

# --- rules ----------------------------------------------------------------
# kind: "diagnosis" for a symptom, "care" for a how-do-I question.
RULES: list[dict] = [
    {
        "id": "yellowing",
        "kind": "diagnosis",
        "title_en": "Yellowing leaves (chlorosis)",
        "title_ar": "اصفرار الأوراق",
        "keywords": [
            "yellow", "yellowing", "yellow leaves", "pale leaves",
            # "صفر" is the stem: it catches صفراء and the everyday صفرا / بيصفر
            # a customer actually types, which the full words above miss.
            "صفر", "اصفرار", "أصفر", "شاحب",
        ],
        "cause_en": "Usually overwatering and poor drainage, then nutrient deficiency (iron or nitrogen), then too little light. Old leaves yellowing one at a time is normal ageing.",
        "cause_ar": "السبب الأكثر شيوعاً الري الزائد وسوء التصريف، ثم نقص المغذيات (الحديد أو النيتروجين)، ثم قلة الضوء. اصفرار الأوراق القديمة واحدة تلو الأخرى طبيعي.",
        "treatment_en": "Check the soil 3 cm down before the next watering and let it dry if it is wet. Make sure the pot drains. If the soil is already dry, feed with a balanced fertiliser following the label on the pack, and move the plant to brighter indirect light.",
        "treatment_ar": "افحص التربة على عمق 3 سم قبل الري القادم واتركها تجف إن كانت رطبة، وتأكد أن الأصيص يصرف. إذا كانت التربة جافة، أضف سماداً متوازناً حسب المكتوب على العلبة، وانقل النبات لضوء غير مباشر أقوى.",
        "confidence": "high",
    },
    {
        "id": "brown_tips",
        "kind": "diagnosis",
        "title_en": "Brown tips or scorched edges",
        "title_ar": "احتراق أطراف الأوراق",
        "keywords": [
            "brown tips", "brown edges", "crispy", "scorch", "burnt tips", "dry tips",
            "أطراف بنية", "جافة", "مقرمشة", "محترقة", "احتراق",
        ],
        "cause_en": "Dry air, salty tap water, irregular watering or direct afternoon sun. In Egypt low indoor humidity and hard water are the usual pair.",
        "cause_ar": "هواء جاف أو ماء عالي الأملاح أو ري غير منتظم أو شمس ظهيرة مباشرة. في مصر الهواء الجاف داخل البيت والماء العالي الأملاح هما السبب المعتاد.",
        "treatment_en": "Water evenly when the top layer dries, let tap water sit overnight before using it, keep the plant out of direct afternoon sun, and raise humidity around it. Trim the brown tip, leaving a thin brown edge so you do not wound living tissue.",
        "treatment_ar": "اسقِ بانتظام عند جفاف الطبقة العليا، واترك ماء الصنبور ليلة قبل الاستخدام، وأبعد النبات عن شمس الظهيرة، وارفع الرطوبة حوله. قص الطرف البني مع ترك حد رفيع حتى لا تجرح النسيج الحي.",
        "confidence": "high",
    },
    {
        "id": "wilting",
        "kind": "diagnosis",
        "title_en": "Wilting or drooping",
        "title_ar": "ذبول النبات",
        "keywords": [
            "wilting", "wilt", "drooping", "droopy", "limp", "soft stems",
            "ذبول", "ذابلة", "متدلي", "رخوة", "تميل",
        ],
        "cause_en": "Either underwatering (soil dry, pot light) or overwatering with root damage (soil wet, stems soft). The soil tells you which.",
        "cause_ar": "إما نقص ري (التربة جافة والأصيص خفيف) أو ري زائد مع تلف الجذور (التربة رطبة والساق رخوة). التربة تحدد السبب.",
        "treatment_en": "Put a finger 3 cm into the soil. Dry: water deeply until it drains and it should recover within hours. Wet and soft: stop watering, tilt the pot to drain, check the roots for brown mush and repot in fresh draining soil if they are damaged.",
        "treatment_ar": "أدخل إصبعك 3 سم في التربة. إن كانت جافة: اسقِ بعمق حتى يخرج الماء من الفتحة وسيعود النبات خلال ساعات. إن كانت رطبة والساق رخوة: أوقف الري، ومِل الأصيص ليصرف، وافحص الجذور فإن كانت بنية طرية أعد الزراعة في تربة جديدة جيدة التصريف.",
        "confidence": "high",
    },
    {
        "id": "root_rot",
        "kind": "diagnosis",
        "title_en": "Root rot",
        "title_ar": "عفن الجذور",
        "keywords": [
            "root rot", "mushy", "rot", "smell", "soggy", "black roots",
            "عفن", "تعفن", "رائحة", "طري", "غارق",
        ],
        "cause_en": "Waterlogged soil starves roots of air. Usually a pot with no drainage hole, heavy soil, or a saucer left full of water.",
        "cause_ar": "التربة الغارقة تحرم الجذور من الهواء، والسبب عادة أصيص بلا فتحة تصريف أو تربة ثقيلة أو طبق ماء متروك ممتلئاً.",
        "treatment_en": "Take the plant out, rinse the roots and cut away anything brown and soft with clean scissors. Repot in fresh, draining mix in a pot with a hole, water once, then wait until the top 3 cm dries before watering again.",
        "treatment_ar": "أخرج النبات واغسل الجذور واقصص كل ما هو بني وطري بمقص نظيف. أعد الزراعة في خليط جديد جيد التصريف بأصيص به فتحة، واسقِ مرة واحدة، ثم انتظر حتى تجف أول 3 سم قبل الري التالي.",
        "confidence": "high",
    },
    {
        "id": "powdery_mildew",
        "kind": "diagnosis",
        "title_en": "Powdery mildew (white powder)",
        "title_ar": "البياض الدقيقي",
        "keywords": [
            "white powder", "powdery", "white coating", "mildew", "flour like",
            "بودرة", "طبقة بيضاء", "بياض", "عفر",
        ],
        "cause_en": "A fungus that spreads in still, humid air with poor airflow.",
        "cause_ar": "فطر ينتشر في الهواء الراكب الرطب مع سوء التهوية.",
        "treatment_en": "Remove the worst leaves, move the plant to better airflow, stop wetting the leaves, and treat with a sulphur or potassium-bicarbonate spray as labelled. Repeat weekly until new growth is clean.",
        "treatment_ar": "أزل أسوأ الأوراق، وحسّن التهوية، وتوقف عن تبليل الأوراق، وعالج برش الكبريت أو بيكربونات البوتاسيوم حسب التعليمات. كرر أسبوعياً حتى ينمو الجديد نظيفاً.",
        "confidence": "high",
    },
    {
        "id": "leaf_spot",
        "kind": "diagnosis",
        "title_en": "Leaf spots (black or brown)",
        "title_ar": "تبقع الأوراق",
        "keywords": [
            "black spots", "dark spots", "spots", "spotting", "leaf spot", "brown spots",
            "بقع", "تبقع", "بقع سوداء", "بقع بنية",
        ],
        "cause_en": "Fungal or bacterial infection, usually after water sat on the leaves, or a pest feeding underneath.",
        "cause_ar": "عدوى فطرية أو بكتيرية، عادة بعد ماء راكد على الأوراق، أو حشرة تتغذى من الأسفل.",
        "treatment_en": "Remove spotted leaves, keep the foliage dry and water the soil instead, improve airflow, and isolate the plant from the others until new leaves come out clean.",
        "treatment_ar": "أزل الأوراق المبقعة، وأبقِ الأوراق جافة واسقِ التربة بدلاً منها، وحسّن التهوية، واعزل النبات عن غيره حتى تخرج أوراق جديدة نظيفة.",
        "confidence": "medium",
    },
    {
        "id": "aphids",
        "kind": "diagnosis",
        "title_en": "Aphids or sap-sucking insects",
        "title_ar": "حشرات المن",
        "keywords": [
            "aphids", "tiny insects", "bugs", "sticky", "honeydew", "green flies",
            "حشرات", "من", "لزج", "ذباب أخضر", "حشرات صغيرة",
        ],
        "cause_en": "Sap-sucking insects, often brought in on a new plant or from an open window.",
        "cause_ar": "حشرات تمتص العصارة، غالباً دخلت مع نبات جديد أو من نافذة مفتوحة.",
        "treatment_en": "Isolate the plant. Wash the stems and the undersides of the leaves with a jet of water, then spray with insecticidal soap or neem oil as labelled, every 5-7 days for three rounds. Check the neighbouring plants.",
        "treatment_ar": "اعزل النبات. اغسل السيقان وأسفل الأوراق بنفاث ماء، ثم رش صابوناً حشرياً أو زيت نيم حسب التعليمات، كل 5 إلى 7 أيام لثلاث مرات. افحص النباتات المجاورة.",
        "confidence": "high",
    },
    {
        "id": "spider_mites",
        "kind": "diagnosis",
        "title_en": "Spider mites",
        "title_ar": "العنكبوت الأحمر",
        "keywords": [
            "webbing", "web", "spider mite", "stippled", "dusty leaves", "tiny dots",
            "خيوط", "عنكبوت", "نقط دقيقة", "باهت",
        ],
        "cause_en": "Spider mites thrive in hot dry air, which is most of the Egyptian summer indoors.",
        "cause_ar": "العنكبوت الأحمر يزدهر في الهواء الحار الجاف، وهو حال معظم البيوت المصرية صيفاً.",
        "treatment_en": "Rinse the plant in the shower or with a strong spray, especially under the leaves, raise the humidity around it, and repeat a soap or oil spray every 5 days for three rounds. Check with a torch: the mites are tiny and sit under the leaves.",
        "treatment_ar": "اغسل النبات تحت الدش أو بنفاث قوي وخصوصاً أسفل الأوراق، وارفع الرطوبة حوله، وكرر رش الصابون أو الزيت كل 5 أيام لثلاث مرات. افحص بضوء: الحشرة دقيقة وتجلس أسفل الورقة.",
        "confidence": "medium",
    },
    {
        "id": "mealybugs",
        "kind": "diagnosis",
        "title_en": "Mealybugs (white cotton)",
        "title_ar": "البق الدقيقي",
        "keywords": [
            "white cotton", "cottony", "mealybug", "fluffy white", "white bugs",
            "قطن", "أبيض قطني", "بق دقيقي", "كتل بيضاء",
        ],
        "cause_en": "Mealybugs hide in leaf joints and under leaves and spread plant to plant.",
        "cause_ar": "البق الدقيقي يختبئ في مفاصل الأوراق وأسفلها وينتشر من نبات لآخر.",
        "treatment_en": "Dab each insect with a cotton bud dipped in rubbing alcohol, then spray with neem oil. Repeat weekly for a month, because eggs hatch between rounds. Isolate the plant meanwhile.",
        "treatment_ar": "امسح كل حشرة بعود قطن مبلل بالكحول، ثم رش زيت النيم. كرر أسبوعياً لمدة شهر لأن البيض يفقس بين المرات. واعزل النبات في هذه الفترة.",
        "confidence": "high",
    },
    {
        "id": "fungus_gnats",
        "kind": "diagnosis",
        "title_en": "Fungus gnats (small flies from the soil)",
        "title_ar": "ذباب التربة",
        "keywords": [
            "gnats", "small flies", "flies from soil", "little black flies",
            "ذباب صغير", "حشرات طائرة", "ذباب التربة",
        ],
        "cause_en": "Constantly wet soil with organic matter on top. The flies are harmless; the larvae in wet soil damage roots.",
        "cause_ar": "تربة رطبة دائماً مع مواد عضوية على السطح. الحشرات الطائرة غير مؤذية لكن اليرقات في التربة الرطبة تؤذي الجذور.",
        "treatment_en": "Let the top 3-4 cm of soil dry between waterings, remove the top layer and replace it with dry grit or sand, and put a yellow sticky trap near the pot. Bottom watering helps while you break the cycle.",
        "treatment_ar": "اترك أول 3 إلى 4 سم من التربة تجف بين الريات، وأزل الطبقة السطحية واستبدلها بحصى أو رمل جاف، وضع مصيدة صفراء لاصقة قرب الأصيص. الري من الأسفل يساعد حتى تنكسر الدورة.",
        "confidence": "medium",
    },
    {
        "id": "chewing_pests",
        "kind": "diagnosis",
        "title_en": "Chewed leaves or holes",
        "title_ar": "ثقوب في الأوراق",
        "keywords": [
            "holes", "chewed", "bite marks", "snails", "slugs", "caterpillar",
            "ثقوب", "قضم", "حلزون", "قواقع", "يرقات",
        ],
        "cause_en": "Snails, slugs or caterpillars, most active at night.",
        "cause_ar": "قواقع أو حلزون أو يرقات، وتنشط ليلاً.",
        "treatment_en": "Look with a torch after dark and remove them by hand. Clear leaves and debris from the soil surface, and use a safe trap or bait away from pets and children.",
        "treatment_ar": "افحص بكشاف بعد المغرب وأزلها يدوياً. نظف الأوراق والبقايا من سطح التربة، واستخدم مصيدة أو طعماً آمناً بعيداً عن الأطفال والحيوانات.",
        "confidence": "medium",
    },
    {
        "id": "sunburn",
        "kind": "diagnosis",
        "title_en": "Sunburn (bleached or white patches)",
        "title_ar": "حروق الشمس",
        "keywords": [
            "sunburn", "bleached", "white patches", "burnt leaves", "sun damage",
            "حروق", "احترقت", "بقع بيضاء", "شمس قوية",
        ],
        "cause_en": "Sudden direct sun on a plant used to indoor light, common when a plant is moved to a balcony in summer.",
        "cause_ar": "شمس مباشرة مفاجئة على نبات تعوّد على ضوء البيت، شائع عند نقل النبات لشرفة صيفاً.",
        "treatment_en": "Move it back to bright indirect light. The burnt patches will not heal but new growth will be fine. Reintroduce sun over two weeks, an hour more each day.",
        "treatment_ar": "أعده إلى ضوء ساطع غير مباشر. البقع المحترقة لن تشفى لكن النمو الجديد سيكون سليماً. أعد تعريضه للشمس على مدى أسبوعين بزيادة ساعة يومياً.",
        "confidence": "high",
    },
    {
        "id": "leaf_drop",
        "kind": "diagnosis",
        "title_en": "Sudden leaf drop",
        "title_ar": "تساقط الأوراق",
        "keywords": [
            "dropping leaves", "leaf drop", "leaves falling", "losing leaves", "shedding",
            "تساقط", "تسقط", "تفقد أوراقها", "ينزل الورق",
        ],
        "cause_en": "A change: move to a new spot, cold draught from an air conditioner, a sudden temperature drop at night, or watering that changed.",
        "cause_ar": "تغيّر ما: نقل لمكان جديد، أو تيار بارد من التكييف، أو انخفاض مفاجئ في حرارة الليل، أو تغيّر في الري.",
        "treatment_en": "Put it back where it was or keep the new spot stable, move it away from air-conditioner air and open windows at night, and keep watering on the same schedule. Most plants stop dropping within two weeks.",
        "treatment_ar": "أعده لمكانه السابق أو ثبّت المكان الجديد، وأبعده عن هواء التكييف والنوافذ المفتوحة ليلاً، وحافظ على نفس جدول الري. معظم النباتات تتوقف عن التساقط خلال أسبوعين.",
        "confidence": "medium",
    },
    {
        "id": "leggy",
        "kind": "diagnosis",
        "title_en": "Leggy growth (long stems, few leaves)",
        "title_ar": "نمو ممتد بلا أوراق",
        "keywords": [
            "leggy", "stretched", "long stems", "gaps between leaves", "not bushy",
            "ممتد", "طويل الساق", "فراغات", "مش كثيف",
        ],
        "cause_en": "Too little light: the plant stretches towards the window.",
        "cause_ar": "قلة الضوء: النبات يتمدد نحو النافذة.",
        "treatment_en": "Move it closer to a window with bright indirect light, rotate the pot a quarter turn each week, and pinch or prune the long stems to force side growth.",
        "treatment_ar": "قرّبه من نافذة بضوء ساطع غير مباشر، وأدر الأصيص ربع دورة أسبوعياً، واقطف أو قص السيقان الطويلة لتشجيع النمو الجانبي.",
        "confidence": "high",
    },
    {
        "id": "watering_how_often",
        "kind": "care",
        "title_en": "How often to water",
        "title_ar": "كم مرة أسقي",
        "keywords": [
            "how often", "when to water", "watering schedule", "how much water", "overwatering", "underwatering",
            "كم مرة", "امتى اسقي", "متى أسقي", "جدول الري", "كمية الماء", "زيادة الري", "نقص الري",
        ],
        "cause_en": "Watering on a calendar rather than on the soil is the most common mistake. In Egypt, summer heat and air conditioning change how fast a pot dries.",
        "cause_ar": "الري بالتقويم بدل فحص التربة هو الخطأ الأكثر شيوعاً. في مصر حرارة الصيف والتكييف يغيّران سرعة جفاف الأصيص.",
        "treatment_en": "Water when the top 3 cm of soil is dry, checked with a finger, not on a fixed day. In summer that is usually every 5-10 days for leafy tropicals and every 2-3 weeks for succulents; in winter, roughly double the interval. Water until it runs out of the drainage hole, then empty the saucer.",
        "treatment_ar": "اسقِ عندما تجف أول 3 سم من التربة بفحص الإصبع لا بيوم محدد. صيفاً عادة كل 5 إلى 10 أيام للنباتات الاستوائية الورقية وكل 2 إلى 3 أسابيع للعصاريات، وشتاءً ضاعف المدة تقريباً. اسقِ حتى يخرج الماء من فتحة التصريف ثم أفرغ الطبق.",
        "confidence": "high",
    },
    {
        "id": "light_how_much",
        "kind": "care",
        "title_en": "How much light",
        "title_ar": "كم يحتاج من الضوء",
        "keywords": [
            "how much light", "light requirements", "sunlight", "shade", "direct sun", "low light",
            "ضوء", "إضاءة", "شمس", "ظل", "ضوء مباشر", "ضوء غير مباشر",
        ],
        "cause_en": "Light is measured by what the spot gets during the day, not by how bright the room looks to your eye.",
        "cause_ar": "الضوء يُقاس بما يصيب المكان خلال اليوم، لا بما يبدو للعين.",
        "treatment_en": "Bright indirect light means a spot near a window where the sun never lands directly on the leaves: a north or east window in Egypt, or 1-2 m back from a south or west one. Direct sun is a few hours of sun actually touching the plant. If you can read a book comfortably without a lamp, that is low light, and only snake plant, ZZ and pothos will be happy there.",
        "treatment_ar": "الضوء الساطع غير المباشر يعني مكاناً قرب نافذة لا تصيب الشمس أوراقه مباشرة: نافذة شمالية أو شرقية في مصر، أو على بعد 1 إلى 2 متر من نافذة جنوبية أو غربية. الشمس المباشرة ساعات تصيب النبات فعلاً. إذا كنت تقرأ كتاباً بلا مصباح بارتياح فهذا ضوء منخفض، ولا يرضى به إلا السانسيفيريا والزاميا والبوتس.",
        "confidence": "high",
    },
    {
        "id": "repotting",
        "kind": "care",
        "title_en": "Repotting",
        "title_ar": "تغيير الأصيص",
        "keywords": [
            "repot", "repotting", "bigger pot", "rootbound", "roots out of drainage", "change pot",
            "تدوير", "أصيص أكبر", "جذور خارجة", "تغيير الأصيص", "نقل النبات",
        ],
        "cause_en": "Roots circling the pot, roots out of the drainage hole, or water running straight through are the signs it is time.",
        "cause_ar": "الجذور الملتفة حول الأصيص أو الخارجة من فتحة التصريف أو مرور الماء مباشرة علامات أن الوقت حان.",
        "treatment_en": "Repot in spring or early summer, into a pot 2-4 cm wider, not more. Use a mix that drains: ordinary garden soil in a pot compacts and suffocates roots. Water after repotting and keep the plant out of direct sun for a week.",
        "treatment_ar": "أعد الزراعة في الربيع أو أول الصيف، في أصيص أوسع 2 إلى 4 سم فقط لا أكثر. استخدم خليطاً جيد التصريف: تراب الحديقة العادي في أصيص يتكتل ويخنق الجذور. اسقِ بعد الزراعة وأبعد النبات عن الشمس المباشرة أسبوعاً.",
        "confidence": "high",
    },
    {
        "id": "fertilising",
        "kind": "care",
        "title_en": "Fertilising",
        "title_ar": "التسميد",
        "keywords": [
            "fertiliser", "fertilizer", "feed", "nutrients", "plant food", "npk",
            "سماد", "تسميد", "غذاء النبات", "مغذيات",
        ],
        "cause_en": "Potted plants exhaust their soil. Feeding is seasonal: growth happens in spring and summer, not in winter.",
        "cause_ar": "النبات في الأصيص يستهلك تربةه. التسميد موسمي: النمو في الربيع والصيف لا في الشتاء.",
        "treatment_en": "Feed every 2-4 weeks from March to September with a balanced liquid fertiliser at half the label dose, on already-moist soil. Stop in winter. Too much shows as brown leaf edges and white crust on the soil.",
        "treatment_ar": "سمّد كل 2 إلى 4 أسابيع من مارس إلى سبتمبر بسماد سائل متوازن حسب المكتوب على العلبة، على تربة رطبة مسبقاً. أوقف في الشتاء. الزيادة تظهر كأطراف بنية وطبقة بيضاء على التربة.",
        "confidence": "high",
    },
    {
        "id": "winter_care",
        "kind": "care",
        "title_en": "Winter care",
        "title_ar": "العناية في الشتاء",
        "keywords": [
            "winter", "cold", "cold damage", "heating", "frost",
            "شتاء", "برد", "صقيع", "تدفئة",
        ],
        "cause_en": "Egyptian winters are mild but indoor nights can drop to 12-15°C, and heating dries the air.",
        "cause_ar": "الشتاء المصري معتدل لكن حرارة الليل داخل البيت قد تنزل إلى 12 إلى 15 درجة، والتدفئة تجفف الهواء.",
        "treatment_en": "Cut watering to roughly half, stop fertilising, move plants off cold floors and away from open windows at night, and keep them away from heater outlets. Water in the morning so the soil is not cold and wet overnight.",
        "treatment_ar": "قلل الري إلى النصف تقريباً، وأوقف التسميد، وارفع النباتات عن الأرض الباردة وبعيداً عن النوافذ المفتوحة ليلاً، وأبعدها عن مخارج الدفاية. اسقِ صباحاً حتى لا تبقى التربة باردة ورطبة ليلاً.",
        "confidence": "high",
    },
    {
        "id": "summer_heat",
        "kind": "care",
        "title_en": "Summer heat",
        "title_ar": "حرارة الصيف",
        "keywords": [
            "summer", "heat", "hot weather", "ac", "air conditioning",
            "صيف", "حرارة", "جو حر", "تكييف",
        ],
        "cause_en": "Cairo summer puts plants between 35-40°C near glass and dry air from air conditioning.",
        "cause_ar": "صيف القاهرة يضع النبات بين 35 إلى 40 درجة قرب الزجاج، مع هواء جاف من التكييف.",
        "treatment_en": "Move plants back from glass that gets afternoon sun, water in the early morning, group plants to raise humidity, and keep them out of the direct path of air conditioning. Check the soil more often: a small pot can dry in two days in July.",
        "treatment_ar": "أبعد النباتات عن الزجاج الذي تصيبه شمس العصر، واسقِ في الصباح الباكر، وجمّع النباتات لرفع الرطوبة، وأبعدها عن مسار التكييف المباشر. افحص التربة أكثر: الأصيص الصغير قد يجف في يومين في يوليو.",
        "confidence": "high",
    },
    {
        "id": "soil_mold",
        "kind": "diagnosis",
        "title_en": "White mould on the soil",
        "title_ar": "عفر أبيض على التربة",
        "keywords": [
            "mold on soil", "white mold", "fuzzy soil", "fungus on soil", "green soil",
            "عفر", "عفن التربة", "طبقة بيضاء على التربة",
        ],
        "cause_en": "Surface mould from a wet surface and poor airflow. Usually harmless to the plant.",
        "cause_ar": "عفر سطحي من رطوبة السطح وقلة التهوية، وغالباً غير مؤذٍ للنبات.",
        "treatment_en": "Scrape off the top centimetre, let the surface dry between waterings, water from below for a while, and improve airflow. If it returns with a sour smell, repot in fresh soil.",
        "treatment_ar": "أزل السنتيمتر الأعلى، واترك السطح يجف بين الريات، واسقِ من الأسفل فترة، وحسّن التهوية. إذا عاد مع رائحة حامضة أعد الزراعة في تربة جديدة.",
        "confidence": "medium",
    },
    {
        "id": "white_crust",
        "kind": "diagnosis",
        "title_en": "White crust on the soil or pot",
        "title_ar": "ترسبات بيضاء على التربة",
        "keywords": [
            "white crust", "salt build up", "white ring", "crust on pot", "hard water",
            "ترسبات", "أملاح", "حلقة بيضاء", "ماء عالي الأملاح",
        ],
        "cause_en": "Salts from tap water and fertiliser collecting as the water evaporates.",
        "cause_ar": "أملاح من ماء الصنبور والسماد تتراكم مع تبخر الماء.",
        "treatment_en": "Flush the pot: water slowly with twice the pot's volume so it runs out of the drainage hole, then let it dry. Do it every few months, and let tap water sit overnight before watering to reduce chlorine.",
        "treatment_ar": "اغسل الأصيص: اسقِ ببطء بحجم ضعف الأصيص حتى يخرج الماء من فتحة التصريف ثم اتركه يجف. افعل ذلك كل بضعة أشهر، واترك ماء الصنبور ليلة قبل الري لتقليل الكلور.",
        "confidence": "high",
    },
    {
        "id": "toxicity",
        "kind": "care",
        "title_en": "Cats, dogs and plant safety",
        "title_ar": "سلامة الحيوانات والنباتات",
        "keywords": [
            "cat", "cats", "dog", "pet", "toxic", "chewing plant", "child",
            "قطة", "قط", "كلب", "حيوان", "سام", "أطفال",
        ],
        "cause_en": "Several common houseplants are irritants if chewed: monstera, philodendron and pothos contain calcium oxalate, and peace lily is irritating rather than dangerous.",
        "cause_ar": "عدة نباتات منزلية شائعة مهيّجة عند القضم: المونستيرا والفيلودندرون والبوتس تحتوي أوكسالات الكالسيوم، وزنبق السلام مهيّج لا خطير.",
        "treatment_en": "Keep those out of reach or hang them, and offer a safe alternative such as spider plant or areca palm. If a pet vomits or drools after chewing, call the vet and take a photo of the plant.",
        "treatment_ar": "أبعدها عن المتناول أو علّقها، ووفر بديلاً آمناً مثل الكلوروفيتوم أو نخيل الأريكا. إذا تقيّأ الحيوان أو سال لعابه بعد القضم، اتصل بالطبيب البيطري وخُذ صورة للنبات.",
        "confidence": "medium",
    },
    {
        "id": "no_flowers",
        "kind": "care",
        "title_en": "Not flowering",
        "title_ar": "لا يزهر",
        "keywords": [
            "not flowering", "no flowers", "buds drop", "won't bloom", "flowering",
            "لا يزهر", "بدون زهور", "البراعم تسقط", "إزهار",
        ],
        "cause_en": "Usually too little direct sun, too much nitrogen fertiliser (leaves at the expense of flowers), or pruning at the wrong time.",
        "cause_ar": "عادة قلة الشمس المباشرة أو سماد نيتروجيني زائد (أوراق على حساب الزهور) أو تقليم في وقت خاطئ.",
        "treatment_en": "Give it the direct sun its species needs, switch to a fertiliser higher in phosphorus and potassium, deadhead spent flowers, and stop pruning a few weeks before the flowering season.",
        "treatment_ar": "وفر الشمس المباشرة التي يحتاجها نوعه، واستخدم سماداً أعلى في الفوسفور والبوتاسيوم، وأزل الزهور الذابلة، وتوقف عن التقليم أسابيع قبل موسم الإزهار.",
        "confidence": "medium",
    },
    # --- from the project's own documents ---------------------------------
    # These five come from the graduation project's source material, not from a
    # general plant-care page: the soilless-culture deck and the ornamental
    # flowers chapter. Each keeps the document's own sentence in its reference
    # fields, for a reviewer, never for the customer. No product, no dose and no
    # mixing rate appears in any of them.
    {
        "id": "soilless_culture",
        "kind": "project",
        "title_en": "Growing without soil",
        "title_ar": "الزراعة بدون تربة",
        "keywords": [
            "soilless", "without soil", "hydroponic", "hydroponics", "nutrient solution",
            "بدون تربة", "هيدروبونيك", "محلول مغذي",
        ],
        "cause_en": "Soilless culture means producing plants away from ordinary agricultural soil: the plant grows in any medium other than natural soil, fed by a nutrient solution.",
        "cause_ar": "الزراعة بدون تربة هي إنتاج النباتات بعيداً عن التربة الزراعية العادية، في أي وسط نمو غير التربة الطبيعية، مع تغذيتها بمحلول مغذي.",
        "treatment_en": "Its advantages, in the project's own words: it can save up to 90% of the water of ordinary cultivation. It also uses less plant food, it works on saline, rocky or otherwise unusable land, and it yields more per unit of area. Its costs are real too: building it is expensive, one fault in the system reaches every plant at once, an infection in the water spreads through the whole system quickly, and large systems need trained labour.",
        "treatment_ar": "مميزاتها كما في المشروع: توفير في المياه يصل إلى 90% عن الزراعة التقليدية. وتوفير في الأسمدة، وإمكانية الزراعة في الأراضي الملحية والصخرية وغير الصالحة، وزيادة الإنتاجية في وحدة المساحة. وعيوبها حقيقية كذلك: ارتفاع تكاليف الإنشاء، وأي خلل في النظام يؤثر على كل النباتات، والعدوى المرضية في الماء تنتقل لكل النباتات بسرعة، والنظم الكبيرة تحتاج عمالة مدربة.",
        "confidence": "high",
        "ref_document": "2-soilless-culture",
        "ref_page": "slides 2-3",
        "ref_text": "هي عملية إنتاج النباتات بعيدا عن التربة الزراعية العادية ... توفير في المياه بنسبة تصل الي 90% عن الزراعة التقليدية ... ارتفاع تكاليف إنشائها ... خطورة العدوى المرضية.",
    },
    {
        "id": "winter_annuals",
        "kind": "project",
        "title_en": "Winter annuals: when to sow and when they flower",
        "title_ar": "الحوليات الشتوية: مواعيد الزراعة والإزهار",
        "keywords": [
            "winter annual", "winter annuals", "autumn sowing",
            "حوليات شتوية", "الحوليات الشتوية", "شتوية", "زراعة الشتاء",
        ],
        "cause_en": "Winter annuals live and flower through winter and spring.",
        "cause_ar": "الحوليات الشتوية تعيش وتزهر في الشتاء والربيع.",
        "treatment_en": "The chapter's calendar: sow the seed in July, August and September, transplant the seedlings in September, October and November, and they flower from December to May.",
        "treatment_ar": "الجدول كما في الفصل: تُزرع البذور في يوليو وأغسطس وسبتمبر، وتُشتل في سبتمبر وأكتوبر ونوفمبر، وتزهر من ديسمبر حتى مايو.",
        "confidence": "high",
        "ref_document": "1-flower-categories",
        "ref_page": "annuals and perennials",
        "ref_text": "الحوليات الشتوية ... تزرع بذورها في يوليو وأغسطس وسبتمبر. وتُشْتَلُ في سبتمبر وأكتوبر ونوفمبر وتزهر من ديسمبر حتى مايو.",
    },
    {
        "id": "summer_annuals",
        "kind": "project",
        "title_en": "Summer annuals: when to sow and when they flower",
        "title_ar": "الحوليات الصيفية: مواعيد الزراعة والإزهار",
        "keywords": [
            "summer annual", "summer annuals",
            "حوليات صيفية", "الحوليات الصيفية", "صيفية", "زراعة الصيف",
        ],
        "cause_en": "Summer annuals spend most of their life in summer.",
        "cause_ar": "الحوليات الصيفية تمضي أكبر فترة من عمرها في الصيف.",
        "treatment_en": "The chapter's calendar: sow from mid-February to April, transplant in May, and they flower from June to November.",
        "treatment_ar": "الجدول كما في الفصل: تُزرع البذور من منتصف فبراير إلى أبريل، وتُشتل في مايو، وتزهر من يونيو إلى نوفمبر.",
        "confidence": "high",
        "ref_document": "1-flower-categories",
        "ref_page": "annuals and perennials",
        "ref_text": "الحوليات الصيفية ... تزرع بذورها في المدة من منتصف فبراير الى أبريل وتشتل ... في شهر مايو وتزهر من يونيو إلى نوفمبر.",
    },
    {
        "id": "annual_vs_perennial",
        "kind": "project",
        "title_en": "Annual or perennial",
        "title_ar": "حولي أم معمر",
        "keywords": [
            "annual or perennial", "annual vs perennial", "perennial", "perennials",
            "الفرق بين الحولي", "حولي ام معمر", "حولي ولا معمر", "الحولي والمعمر",
            "معمر", "معمرة", "المعمرات",
        ],
        "cause_en": "An annual germinates, grows, flowers and dies inside one growing season, in under a year. A perennial keeps its place for several years and renews its growth every year.",
        "cause_ar": "الحولي ينبت وينمو ويزهر وينهي حياته داخل موسم نمو واحد، في أقل من سنة. والمعمر يبقى في مكانه عدة سنين ويتجدد نموه كل عام.",
        "treatment_en": "Perennials split the same way annuals do: winter perennials flower with the winter annuals from December to May, and summer perennials flower with the summer annuals from June to November.",
        "treatment_ar": "المعمرات تنقسم بنفس الطريقة: معمرات شتوية تزهر مع الحوليات الشتوية من ديسمبر إلى مايو، ومعمرات صيفية تزهر مع الحوليات الصيفية من يونيو إلى نوفمبر.",
        "confidence": "high",
        "ref_document": "1-flower-categories",
        "ref_page": "annuals and perennials",
        "ref_text": "الحوليات ... تنهي حياتها في أقل من سنة ... المعمرات ... تبقى في مكانها عدة سنين ... معمرات شتوية ... ومعمرات صيفية.",
    },
    {
        "id": "flowering_bulbs",
        "kind": "project",
        "title_en": "Flowering bulbs",
        "title_ar": "الأبصال المزهرة",
        "keywords": [
            "bulb", "bulbs", "flowering bulbs",
            "أبصال", "الأبصال المزهرة", "نرجس", "توليب",
        ],
        "cause_en": "Flowering bulbs are the second group of ornamental flowering plants, after the seed-grown ones.",
        "cause_ar": "الأبصال المزهرة هي المجموعة الثانية من نباتات الزينة المزهرة، بعد النباتات التي تتكاثر بالبذور.",
        "treatment_en": "They are grown and multiplied by vegetative propagation through the bulb. Seed is used only when a new variety is wanted, because seedlings do not keep the parent's variety.",
        "treatment_ar": "تتكاثر وتنجح زراعتها بطريقة التكاثر الخضري بالأبصال، ولا تُستخدم البذور إلا عند الرغبة في استنباط أصناف وسلالات جديدة، لأن الشتلات لا تحفظ صنف الأم.",
        "confidence": "high",
        "ref_document": "1-flower-categories",
        "ref_page": "flowering bulbs",
        "ref_text": "الابصال المزهرة ... تتكاثر وتنجح زراعتها بطريقة التكاثر الخضري بالأبصال (ويمكن اكثارها عن طريق بذورها عند الرغبة في استنباط أصناف وسلالات حديثة).",
    },
]

DISCLAIMER_EN = (
    "General plant-care guidance. For a serious infestation or a valuable collection, "
    "consult a horticulturist or an agricultural engineer."
)
DISCLAIMER_AR = (
    "إرشاد عام للعناية بالنباتات. في الإصابات الشديدة أو المجموعات الثمينة، استشر مهندساً زراعياً."
)


# --- product link ---------------------------------------------------------
# The AI Doctor matches aliases as substrings, which is right for a chat
# message and wrong for a shop. A product link must be exact: "Basil Seeds
# (100)" contains "basil" and must not inherit basil the herb's care facts.
import re as _re


def _norm_name(value: str | None) -> str:
    text = _re.sub(r"[^0-9a-z\u0600-\u06ff]+", " ", (value or "").lower())
    return " ".join(text.split())


_ALIAS_TO_SLUG: dict[str, str] = {}
for _slug, _plant in PLANTS.items():
    for _alias in list(_plant["en"]) + list(_plant["ar"]) + [_slug.replace("_", " ")]:
        key = _norm_name(_alias)
        if key:
            _ALIAS_TO_SLUG.setdefault(key, _slug)


def resolve_plant_slug(name: str | None, name_ar: str | None = None) -> str | None:
    """Exact alias match against the whole product name, or None.

    No substring matching, no fuzzy matching, no guessing: an unmatched
    product simply has no plant link and shows no care facts.
    """
    for candidate in (name, name_ar):
        key = _norm_name(candidate)
        if key and key in _ALIAS_TO_SLUG:
            return _ALIAS_TO_SLUG[key]
    return None


def care_facts(slug: str | None) -> dict | None:
    """The four facts that are true per species: light, water, soil, final size.

    Every figure is quoted from the species' RHS plant profile (see
    docs/care-facts-sources.md). The size line carries its condition because the
    RHS figures are the sizes of a plant that can grow freely; a pot on a balcony
    is not that, and a bare number would borrow the source's authority for
    something it did not say. Pet safety is a general care rule, not a species
    fact, so it is not returned here.
    """
    if not slug:
        return None
    plant = PLANTS.get(slug)
    if not plant:
        return None
    return {
        "plant_slug": slug,
        "light_en": plant["light_en"],
        "light_ar": plant["light_ar"],
        "water_en": plant["note_en"],
        "water_ar": plant["note_ar"],
        "soil_en": plant.get("soil_en"),
        "soil_ar": plant.get("soil_ar"),
        "size_en": plant.get("size_en"),
        "size_ar": plant.get("size_ar"),
    }
