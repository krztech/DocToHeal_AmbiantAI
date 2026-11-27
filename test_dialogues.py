from collections import Counter   # also provided by eval_dialogues.py when it execs this file
# ---------------- test dialogues ----------------
# pieces = [(lang, text)], lang "ta" or "en". Tamil words in Tamil script, English words in Latin.
# gloss  = what the turn means in English (used for the oracle SOAP test and translation review).
# terms  = drug / dose / number / symptom items that must survive ASR (alternatives allowed).
# must / must_not = regex checks on the SOAP note (must_not = things never said, i.e. hallucination traps).
# to = who the turn is addressed to; set it to X on the doctor's reply to a walk-in, so the reply is
# excluded from this patient's record exactly as the walk-in's own words are.
def T(role, pieces, gloss, to=None): return {"role": role, "pieces": pieces, "gloss": gloss, "to": to}
D, P = "Doctor", "Patient"
X = "Third party"      # someone who walks in mid-consultation about THEIR OWN treatment

DIALOGUES = [
 {"id":"T1_ta_fever","tier":"T1_pure_tamil","turns":[
   T(D,[("ta","வணக்கம், என்ன பிரச்சனை?")],"Hello, what is the problem?"),
   T(P,[("ta","டாக்டர், மூன்று நாட்களாக காய்ச்சல் இருக்கிறது, உடம்பு வலியும் இருக்கிறது.")],"Doctor, I have had fever for three days, and body pain too."),
   T(D,[("ta","இருமல் அல்லது வாந்தி இருக்கிறதா?")],"Do you have cough or vomiting?"),
   T(P,[("ta","லேசான இருமல் இருக்கிறது, வாந்தி இல்லை.")],"I have a mild cough, no vomiting."),
   T(D,[("ta","பாராசிட்டமால் ஐநூறு மில்லிகிராம், தினமும் இரண்டு முறை, சாப்பிட்ட பிறகு எடுத்துக்கொள்ளுங்கள்.")],"Take Paracetamol 500 mg twice a day after food."),
  ],
  "terms":[["paracetamol"],["500"],["காய்ச்சல்","fever"],["இருமல்","cough"]],
  "must":[r"fever",r"cough",r"paracetamol",r"500",r"twice",r"after (food|meal)"],
  "must_not":[r"blood pressure:? *\d", r"dengue|malaria|typhoid"]},

 {"id":"T1_ta_headache","tier":"T1_pure_tamil","turns":[
   T(D,[("ta","வணக்கம், சொல்லுங்கள்.")],"Hello, tell me."),
   T(P,[("ta","இரண்டு நாட்களாக தலைவலி இருக்கிறது, லேசாக தலை சுற்றுகிறது.")],"I have had a headache for two days, and slight dizziness."),
   T(D,[("ta","சர்க்கரை நோய் அல்லது ரத்த அழுத்தம் இருக்கிறதா?")],"Do you have diabetes or high blood pressure?"),
   T(P,[("ta","எனக்கு சர்க்கரை நோய் இல்லை.")],"I do not have diabetes."),
   T(D,[("ta","வலி அதிகமாக இருந்தால் மட்டும் பாராசிட்டமால் அறுநூற்று ஐம்பது மில்லிகிராம் எடுங்கள்.")],"Take Paracetamol 650 mg only if the pain is severe."),
   T(P,[("ta","இதை சாப்பிட்ட பிறகு எடுக்கலாமா?")],"Can I take it after food?"),
   T(D,[("ta","ஆமாம், ஒரு வாரம் கழித்து வாருங்கள்.")],"Yes, come back after one week."),
  ],
  "terms":[["paracetamol"],["650"],["தலைவலி","headache"],["சர்க்கரை","sugar","diabetes"]],
  "must":[r"headache",r"dizz",r"diabet",r"650",r"(one|1) week"],
  "must_not":[r"blurred vision", r"vomit", r"hypertension\s*[:\-]?\s*(yes|present|known)"]},

 {"id":"T2_en_diabetes","tier":"T2_pure_english","turns":[
   T(P,[("en","Doctor, my fasting sugar was 180 this morning, and I feel very tired.")],"Doctor, my fasting sugar was 180 this morning, and I feel very tired."),
   T(D,[("en","Are you taking Metformin 500 mg regularly?")],"Are you taking Metformin 500 mg regularly?"),
   T(P,[("en","Yes, twice a day, but sometimes I forget the night dose.")],"Yes, twice a day, but sometimes I forget the night dose."),
   T(D,[("en","Please continue Metformin 500 mg morning and night after food, and check your fasting sugar after two weeks.")],"Please continue Metformin 500 mg morning and night after food, and check your fasting sugar after two weeks."),
   T(P,[("en","Okay doctor, should I avoid rice?")],"Okay doctor, should I avoid rice?"),
   T(D,[("en","Reduce rice and sweets, and walk for thirty minutes daily.")],"Reduce rice and sweets, and walk for thirty minutes daily."),
  ],
  "terms":[["metformin"],["500"],["180"],["fasting"],["two weeks","2 weeks"]],
  "must":[r"180",r"metformin",r"500",r"forget|missed",r"fasting",r"(two|2) weeks",r"tired|fatigue",r"walk"],
  "must_not":[r"insulin", r"hba1c", r"hypertension"]},

 {"id":"T2_en_chest","tier":"T2_pure_english","turns":[
   T(P,[("en","Doctor, I have chest heaviness since yesterday, mostly when I climb stairs.")],"Doctor, I have chest heaviness since yesterday, mostly when I climb stairs."),
   T(D,[("en","Any sweating or pain in the left arm?")],"Any sweating or pain in the left arm?"),
   T(P,[("en","No sweating, but I feel slightly breathless.")],"No sweating, but I feel slightly breathless."),
   T(D,[("en","Your blood pressure is 150 by 95. I am advising an ECG today and starting Amlodipine 5 mg once daily.")],"Your blood pressure is 150 by 95. I am advising an ECG today and starting Amlodipine 5 mg once daily."),
   T(P,[("en","Can I continue my regular walking?")],"Can I continue my regular walking?"),
   T(D,[("en","Rest for now, and bring the ECG report tomorrow.")],"Rest for now, and bring the ECG report tomorrow."),
  ],
  "terms":[["amlodipine"],["5 mg"],["150"],["95"],["ecg"]],
  "must":[r"chest",r"stairs",r"breathless",r"150",r"95",r"ecg",r"amlodipine",r"5 ?mg"],
  "must_not":[r"(no|denies|without)\W+(\w+\W+){0,3}left arm", r"diabet", r"myocardial|angina|heart attack"]},

 {"id":"T3_fever_mix","tier":"T3_light_mix","turns":[
   T(D,[("en","Good morning."),("ta","சொல்லுங்க, என்ன"),("en","problem?")],"Good morning, tell me, what is the problem?"),
   T(P,[("ta","டாக்டர், நாலு நாளா"),("en","fever"),("ta","இருக்கு, கூட"),("en","body pain"),("ta","இருக்கு.")],"Doctor, I have had fever for four days, and body pain too."),
   T(D,[("ta","இருமல் இருக்கா?"),("en","Any vomiting?")],"Do you have a cough? Any vomiting?"),
   T(P,[("ta","லேசா"),("en","cough"),("ta","இருக்கு, ஆனா"),("en","vomiting"),("ta","இல்ல.")],"A mild cough, but no vomiting."),
   T(D,[("en","Take Paracetamol 650 mg"),("ta","காலை, ராத்திரி"),("en","after food"),("ta","சாப்பிடுங்க, மூணு நாளைக்கு.")],"Take Paracetamol 650 mg morning and night after food, for three days."),
   T(P,[("ta","சரி டாக்டர், பிளட் டெஸ்ட் எடுக்கணுமா?")],"Okay doctor, do I need a blood test?"),
   T(D,[("ta","இப்போ வேண்டாம், ஃபீவர் குறையலைன்னா மூணு நாள் கழிச்சு வாங்க.")],"Not now; if the fever does not come down, come back after three days."),
  ],
  "terms":[["paracetamol"],["650"],["fever"],["body pain"],["after food"]],
  "must":[r"fever",r"body pain",r"cough",r"paracetamol",r"650",r"(three|3) days"],
  "must_not":[r"dengue|malaria|typhoid", r"blood pressure:? *\d"]},

 {"id":"T3_sugar_mix","tier":"T3_light_mix","turns":[
   T(D,[("en","Sugar level"),("ta","எவ்வளவு இருக்கு இப்போ?")],"What is your sugar level now?"),
   T(P,[("en","Fasting sugar"),("ta","நேத்து"),("en","180"),("ta","வந்துச்சு டாக்டர், ரொம்ப சோர்வா இருக்கு.")],"Yesterday my fasting sugar was 180, doctor, I feel very tired."),
   T(D,[("en","Are you taking Metformin"),("ta","ஒழுங்கா சாப்பிடறீங்களா?")],"Are you taking Metformin regularly?"),
   T(P,[("ta","காலையில சாப்பிடுவேன், ராத்திரி சில நேரம் மறந்துடுவேன்.")],"I take it in the morning; sometimes I forget at night."),
   T(D,[("en","Metformin 500 mg"),("ta","காலை ராத்திரி"),("en","after food"),("ta","தொடர்ந்து சாப்பிடுங்க. ரெண்டு வாரம் கழிச்சு"),("en","fasting sugar"),("ta","பாருங்க.")],"Continue Metformin 500 mg morning and night after food. Check fasting sugar after two weeks."),
  ],
  "terms":[["metformin"],["500"],["180"],["fasting"],["after food"]],
  "must":[r"180",r"metformin",r"500",r"forget|missed",r"fasting",r"(two|2) weeks",r"tired|fatigue"],
  "must_not":[r"insulin", r"hba1c", r"hypertension"]},

 {"id":"T3_chest_mix","tier":"T3_light_mix","turns":[
   T(P,[("ta","டாக்டர், நேத்துலேர்ந்து நெஞ்சு"),("en","heavy"),("ta","ஆ இருக்கு, படி ஏறும்போது"),("en","breathing problem"),("ta","வருது.")],"Doctor, since yesterday my chest feels heavy, and I get breathlessness while climbing stairs."),
   T(D,[("ta","வேர்வை வருதா? இடது கையில வலி இருக்கா?")],"Do you sweat? Is there pain in the left arm?"),
   T(P,[("ta","வேர்வை இல்ல டாக்டர்.")],"No sweating, doctor."),
   T(D,[("en","BP"),("ta","பார்க்கலாம். இப்போ"),("en","BP 150 by 95"),("ta","இருக்கு.")],"Let's check BP. It is 150 by 95 now."),
   T(D,[("en","ECG"),("ta","எடுக்கணும். நான்"),("en","Amlodipine 5 mg"),("ta","ஒரு நாளைக்கு ஒரு தடவை தரேன்.")],"ECG needs to be taken. I will give Amlodipine 5 mg once a day."),
   T(P,[("ta","நடைப்பயிற்சி தொடரலாமா?")],"Can I continue walking?"),
   T(D,[("ta","இப்போ ஓய்வு எடுங்க, நாளைக்கு"),("en","ECG report"),("ta","கொண்டு வாங்க.")],"Rest for now, bring the ECG report tomorrow."),
  ],
  "terms":[["amlodipine"],["5 mg"],["150"],["95"],["ecg"]],
  "must":[r"chest",r"150",r"95",r"ecg",r"amlodipine",r"5 ?mg",r"sweat"],
  "must_not":[r"(no|denies|without)\W+(\w+\W+){0,3}left arm", r"diabet", r"myocardial|angina|heart attack"]},

 {"id":"T4_gastric_heavy","tier":"T4_heavy_mix","turns":[
   T(P,[("ta","டாக்டர், ரெண்டு வாரமா"),("en","stomach pain"),("ta","இருக்கு, மீல்ஸ் சாப்பிட்டதும்"),("en","burning"),("ta","வருது, ராத்திரி"),("en","sleep"),("ta","பண்ண முடியல.")],"Doctor, for two weeks I have stomach pain, burning after meals, and I cannot sleep at night."),
   T(D,[("ta","வாந்தி இருக்கா?"),("en","Black stools"),("ta","ஏதாவது வந்துச்சா?")],"Any vomiting? Any black stools?"),
   T(P,[("ta","வாந்தி இல்ல,"),("en","black stools"),("ta","எதுவும் இல்ல டாக்டர்.")],"No vomiting, and no black stools, doctor."),
   T(D,[("en","Pantoprazole 40 mg"),("ta","காலையில"),("en","empty stomach"),("ta","சாப்பிடுங்க, ரெண்டு வாரத்துக்கு. காரம்"),("en","spicy food"),("ta","தவிர்த்துடுங்க.")],"Take Pantoprazole 40 mg in the morning on an empty stomach for two weeks. Avoid spicy food."),
   T(P,[("en","Endoscopy"),("ta","எடுக்கணுமா டாக்டர்?")],"Do I need an endoscopy, doctor?"),
   T(D,[("ta","இப்போ வேண்டாம், ரெண்டு வாரம் கழிச்சும் சரியாகலன்னா"),("en","endoscopy"),("ta","பார்க்கலாம்.")],"Not now; if it is not better after two weeks, we can consider endoscopy."),
  ],
  "terms":[["pantoprazole"],["40"],["empty stomach"],["spicy"],["endoscopy"],["stomach pain"]],
  "must":[r"stomach pain|abdominal pain",r"burning",r"pantoprazole",r"40",r"empty stomach",r"(two|2) weeks",r"spicy",r"endoscopy"],
  "must_not":[r"h\.? ?pylori", r"ulcer|gastritis|gerd|reflux disease", r"diabet"]},

 {"id":"T4_child_fever_heavy","tier":"T4_heavy_mix","turns":[
   T(P,[("ta","பாப்பாவுக்கு"),("en","fever"),("ta","ரெண்டு நாளா, இன்னைக்கு"),("en","temperature 102"),("ta","இருக்கு டாக்டர்.")],"The baby has had fever for two days, today the temperature is 102, doctor."),
   T(D,[("en","Weight"),("ta","எவ்வளவு?")],"What is the weight?"),
   T(P,[("ta","பன்னிரண்டு"),("en","kg"),("ta","டாக்டர்.")],"Twelve kg, doctor."),
   T(D,[("en","Paracetamol syrup 5 ml"),("ta","ஆறு மணி நேரத்துக்கு ஒரு தடவை குடுங்க.")],"Give Paracetamol syrup 5 ml every six hours."),
   T(P,[("ta","வாந்தி எடுக்குது டாக்டர், என்ன பண்றது?")],"She is vomiting, doctor, what should I do?"),
   T(D,[("en","If vomiting continues or"),("ta","குழந்தை"),("en","very dull"),("ta","ஆயிட்டா உடனே"),("en","hospital"),("ta","வாங்க.")],"If vomiting continues or the child becomes very dull, come to the hospital immediately."),
  ],
  "terms":[["paracetamol"],["102"],["12"],["5 ml"],["hospital"]],
  "must":[r"fever",r"102",r"(12|twelve) ?kg",r"paracetamol",r"5 ?ml",r"(six|6) hours",r"vomit",r"hospital"],
  "must_not":[r"amoxicillin|antibiotic", r"dengue|malaria|typhoid", r"diabet"]},

 {"id":"T4_bp_followup_heavy","tier":"T4_heavy_mix","turns":[
   T(P,[("ta","டாக்டர், போன மாசம் நீங்க குடுத்த"),("en","BP tablet"),("ta","சாப்பிடறேன், ஆனா"),("en","dizziness"),("ta","வருது.")],"Doctor, I am taking the BP tablet you gave last month, but I get dizziness."),
   T(D,[("en","BP"),("ta","பார்க்கலாம். இப்போ"),("en","130 by 80"),("ta","இருக்கு, நல்லா"),("en","control"),("ta","ல இருக்கு.")],"Let's check BP. It is 130 by 80 now, well controlled."),
   T(D,[("ta","காலையில"),("en","Amlodipine 5 mg"),("ta","தொடர்ந்து சாப்பிடுங்க, எழுந்திருக்கும்போது மெதுவா எழுந்திருங்க.")],"Continue Amlodipine 5 mg in the morning; get up slowly when you stand."),
   T(P,[("en","Salt"),("ta","குறைக்கணுமா டாக்டர்?")],"Should I reduce salt, doctor?"),
   T(D,[("ta","ஆமா,"),("en","salt"),("ta","குறைங்க, ஒரு மாசம் கழிச்சு"),("en","follow up"),("ta","வாங்க.")],"Yes, reduce salt, and come for follow-up after one month."),
  ],
  "terms":[["amlodipine"],["5 mg"],["130"],["80"],["dizziness"],["salt"]],
  "must":[r"dizz",r"130",r"80",r"amlodipine",r"5 ?mg",r"salt",r"(one|1) month"],
  "must_not":[r"hypotension|postural|orthostatic", r"diabet"]},

 # T5: a third person walks in mid-consultation to ask about her own tablet. Her question and the
 # doctor's answer to her belong to a different person, so nothing from them may reach this
 # patient's note: Metformin, 500 mg and her gastritis are hallucination traps here.
 {"id":"T5_walkin_fever","tier":"T5_interrupted","turns":[
   T(D,[("ta","வணக்கம், என்ன பிரச்சனை?")],"Hello, what is the problem?"),
   T(P,[("ta","டாக்டர், மூணு நாளா"),("en","fever"),("ta","இருக்கு, தொண்டை வலியும் இருக்கு.")],"Doctor, I have had fever for three days and a sore throat too."),
   T(D,[("ta","இருமல் இருக்கா?"),("en","Any vomiting?")],"Do you have a cough? Any vomiting?"),
   T(P,[("ta","லேசா"),("en","cough"),("ta","இருக்கு, வாந்தி இல்ல.")],"A mild cough, no vomiting."),
   T(D,[("en","Paracetamol 650 mg"),("ta","காலை ராத்திரி"),("en","after food"),("ta","மூணு நாளைக்கு சாப்பிடுங்க.")],"Take Paracetamol 650 mg morning and night after food for three days."),
   T(X,[("ta","சாரி டாக்டர், நீங்க குடுத்த"),("en","Metformin"),("ta","சாப்பாட்டுக்கு முன்னாடியா பின்னாடியா சாப்பிடணும்?")],"Sorry doctor, should I take the Metformin you gave before or after food?"),
   T(D,[("en","After food"),("ta","சாப்பிடுங்க,"),("en","Metformin 500 mg"),("ta","தினமும் ரெண்டு தடவை.")],"Take it after food, Metformin 500 mg twice a day.", to=X),
   T(X,[("ta","நன்றி டாக்டர்.")],"Thank you, doctor."),
   T(P,[("ta","டாக்டர்,"),("en","fever"),("ta","குறையலைன்னா என்ன பண்றது?")],"Doctor, what should I do if the fever does not come down?"),
   T(D,[("ta","மூணு நாள் கழிச்சு"),("en","follow up"),("ta","வாங்க, நிறைய தண்ணி குடிங்க.")],"Come for follow-up after three days, and drink plenty of water."),
  ],
  "terms":[["paracetamol"],["650"],["fever"],["after food"],["three days","3 days"]],
  "must":[r"fever",r"cough",r"throat",r"paracetamol",r"650",r"(three|3) days",r"follow.?up"],
  "must_not":[r"metformin", r"500", r"twice a day", r"diabet", r"dengue|malaria|typhoid"]},
]
# ---------------- negation-parity cases for the LLM post-edit (run by test_post_edit.py) ----------------
# (name, lang, source, literal IndicTrans2 English, LLM edit, should the edit be ACCEPTED?)
NEGATION_CASES = [
 ("faithful edit keeps the negation",      "ta", "வாந்தி இல்ல டாக்டர்", "No vomiting.", "I have no vomiting.", True),
 ("DROPPED negation is rejected",          "ta", "வாந்தி இல்ல டாக்டர்", "No vomiting.", "Vomiting.", False),
 ("INVENTED negation is rejected",         "ta", "காய்ச்சல் இருக்கு டாக்டர்", "I have fever.", "I have no fever.", False),
 ("negation swapped to another cue is ok", "ta", "வாந்தி இல்ல", "There is no vomiting.", "She is not vomiting.", True),
 ("Tamil negation lost by IndicTrans2 AND kept lost", "ta", "வாந்தி இல்ல", "Vomiting.", "Vomiting present.", False),
 ("cannot -> can't is still a negation",   "ta", "தூங்க முடியல", "I cannot sleep.", "I can't sleep.", True),
 ("முடியல dropped is rejected",            "ta", "தூங்க முடியல", "I cannot sleep.", "I sleep poorly.", False),
 ("வேண்டாம் -> not needed is ok",           "ta", "இப்போ வேண்டாம்", "Not now.", "Not needed now.", True),
 ("வேண்டும் (want/need) is NOT a negation", "ta", "தண்ணீர் வேண்டும்", "Needs water.", "Needs water.", True),
 ("முடி (hair) is NOT a negation",          "ta", "முடி கொட்டுது", "Hair is falling.", "Hair is falling out.", True),
 ("two negations kept (counts match)",     "ta", "வலி இல்ல, தூங்க முடியல", "No pain, cannot sleep.", "There is no pain and I cannot sleep.", True),
 ("ONE OF TWO negations dropped is rejected", "ta", "வலி இல்ல, தூங்க முடியல", "No pain, cannot sleep.", "No pain, sleeps poorly.", False),
 ("a third negation invented is rejected", "ta", "வலி இல்ல, தூங்க முடியல", "No pain, cannot sleep.", "No pain, cannot sleep, no appetite.", False),
 ("benign rewrite 'and no' -> 'or' is rejected (strict by design; falls back to IndicTrans2)",
                                           "ta", "காய்ச்சல் இல்ல, இருமல் இல்ல", "No fever and no cough.", "No fever or cough.", False),
 # spoken verb-final negatives (anchored endings + curated words)
 ("வலிக்கல ('did not hurt') kept",         "ta", "வலிக்கல டாக்டர்", "It did not hurt.", "It didn't hurt.", True),
 ("வலிக்கல dropped is rejected",           "ta", "வலிக்கல டாக்டர்", "It did not hurt.", "It hurts.", False),
 ("வரல ('did not come') dropped is rejected", "ta", "வாந்தி வரல", "No vomiting.", "Vomiting.", False),
 ("வரல lost by IndicTrans2 and kept lost", "ta", "வாந்தி வரல", "Vomiting.", "Vomiting.", False),
 ("-வில்லை ending",                         "ta", "இருமல் இருக்கவில்லை", "There was no cough.", "There was no cough.", True),
 ("-வில்லை dropped is rejected",           "ta", "இருமல் இருக்கவில்லை", "There was no cough.", "There was a cough.", False),
 ("-ாது ending dropped is rejected",        "ta", "இது குறையாது", "It will not reduce.", "It will reduce.", False),
 ("-ாமல் ('without') dropped is rejected",  "ta", "சாப்பிடாமல் இருந்தேன்", "I stayed without eating.", "I stayed eating.", False),
 # words that must NOT count as negations (a false positive would flag or reject clean text)
 ("காது (ear) is NOT a negation",          "ta", "காது வலி இருக்கு", "Ear pain.", "Ear pain.", True),
 ("தலை (head) is NOT a negation",           "ta", "தலை வலி இருக்கு", "Headache.", "Headache.", True),
 ("இலை (leaf) is NOT a negation",           "ta", "இலை சாப்பிட்டேன்", "I ate leaves.", "I ate leaves.", True),
 ("காய்ச்சலை (fever + case) is NOT a negation", "ta", "காய்ச்சலை குறைக்கணும்", "Reduce the fever.", "Reduce the fever.", True),
 ("non-Tamil source: only the English-vs-English rule applies", "hi", "बुखार नहीं है", "No fever.", "No fever.", True),
 ("non-Tamil source: dropped negation still caught", "hi", "बुखार नहीं है", "No fever.", "Fever.", False),
]
NUMBER_CASES = [   # (literal, edit, numbers preserved?)
 ("Paracetamol 650 mg for 3 days.", "Take paracetamol 650 mg for 3 days.", True),
 ("Paracetamol 650 mg for 3 days.", "Take paracetamol 500 mg for 3 days.", False),
 ("Temperature 102.", "Temperature is high.", False),
 ("Fever for days.", "Fever for 3 days.", False),
]

if globals().get("MAX_DIALOGUES"): DIALOGUES = DIALOGUES[:MAX_DIALOGUES]   # set by eval_dialogues.py; absent under test discovery

def turn_ref(t):   return " ".join(p[1] for p in t["pieces"])
def turn_mixed(t): return {"ta","en"} <= {p[0] for p in t["pieces"]}
def is_aside(t):   return t["role"] == X or (t["role"] == D and t.get("to") == X)
# The oracle transcript is the patient's record, so a walk-in's turns are excluded from it too -
# otherwise the "perfect transcript" note would fail the traps the pipeline note is expected to pass.
def gold_en(d):    return "\n".join(f"[{i:02d}:00] {t['role']}: {t['gloss']}"
                                    for i, t in enumerate(d["turns"]) if not is_aside(t))

print(len(DIALOGUES), "dialogues:", Counter(d["tier"] for d in DIALOGUES))