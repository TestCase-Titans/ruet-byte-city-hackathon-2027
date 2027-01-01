"""Reply and report templates in Bangla, Banglish and English (used when the LLM is off or down).

They state only what happened and what to do next. They never promise a refund, name another
person's account, or say which check failed (plan §11).
"""

from app.contract import Outcome

CALLER = {
    Outcome.RECOVERED: {
        "en": "We traced the money taken from your account and the bank holding it has frozen "
        "all of it ({frozen} Tk). Your bank will contact you about the next steps.",
        "banglish": "Apnar account theke jawa taka amra trace korechi. Je bank e taka gese, "
        "sekhane puro {frozen} Tk freeze kora hoyeche. Apnar bank porer dhap niye jogajog korbe.",
        "bn": "আপনার অ্যাকাউন্ট থেকে যাওয়া টাকা আমরা খুঁজে পেয়েছি। যে ব্যাংকে টাকা গেছে, সেখানে "
        "পুরো {frozen} টাকা ফ্রিজ করা হয়েছে। পরের ধাপ নিয়ে আপনার ব্যাংক যোগাযোগ করবে।",
    },
    Outcome.PARTIAL: {
        "en": "We traced the money and {frozen} Tk of the {stolen} Tk taken has been frozen. "
        "The rest had already been withdrawn or moved out of reach. Your bank has our full report.",
        "banglish": "Amra taka trace korechi. {stolen} Tk er moddhe {frozen} Tk freeze kora "
        "hoyeche. Baki taka age-i tule neya ba sorano hoyechilo. Apnar bank puro report peyeche.",
        "bn": "আমরা টাকা খুঁজে পেয়েছি। {stolen} টাকার মধ্যে {frozen} টাকা ফ্রিজ করা হয়েছে। বাকি "
        "টাকা আগেই তুলে নেওয়া বা সরানো হয়েছিল। আপনার ব্যাংক পুরো রিপোর্ট পেয়েছে।",
    },
    Outcome.LOST: {
        "en": "We traced the money, but it had already been withdrawn before a freeze could take "
        "effect. Your bank has our full report and will tell you what it can do.",
        "banglish": "Amra taka trace korechi, kintu freeze er age-i taka tule neya hoyechilo. "
        "Apnar bank puro report peyeche, tara janabe ki kora jay.",
        "bn": "আমরা টাকা খুঁজে পেয়েছি, কিন্তু ফ্রিজ হওয়ার আগেই তা তুলে নেওয়া হয়েছিল। আপনার "
        "ব্যাংক পুরো রিপোর্ট পেয়েছে এবং কী করা যায় তা জানাবে।",
    },
    Outcome.REJECTED: {
        "en": "We checked the bank records for this payment and could not confirm that it was "
        "taken without your permission, so no bank was asked to freeze money. If you believe "
        "this is wrong, please contact your bank's complaints desk with the details.",
        "banglish": "Amra ei payment er bank record check korechi, kintu apnar onumoti chara "
        "taka neya hoyeche eta nishchit korte parini, tai kono bank ke freeze korte bola hoyni. "
        "Vul mone hole apnar bank er complaint desk e jogajog korun.",
        "bn": "আমরা এই পেমেন্টের ব্যাংক রেকর্ড দেখেছি, কিন্তু আপনার অনুমতি ছাড়া টাকা নেওয়া হয়েছে "
        "তা নিশ্চিত করতে পারিনি, তাই কোনো ব্যাংককে ফ্রিজ করতে বলা হয়নি। ভুল মনে হলে আপনার "
        "ব্যাংকের অভিযোগ ডেস্কে যোগাযোগ করুন।",
    },
    Outcome.RELEASED: {
        "en": "We checked your request against the bank records. They support it, so the freeze "
        "on {frozen} Tk has been lifted.",
        "banglish": "Apnar onurodh bank record er sathe milie dekhechi. Record apnar kotha support "
        "kore, tai {frozen} Tk er freeze tule neya hoyeche.",
        "bn": "আপনার অনুরোধ ব্যাংকের রেকর্ডের সঙ্গে মিলিয়ে দেখেছি। রেকর্ড আপনার কথা সমর্থন করে, "
        "তাই {frozen} টাকার ফ্রিজ তুলে নেওয়া হয়েছে।",
    },
    Outcome.RELEASE_REFUSED: {
        "en": "We checked your request against the bank records and cannot lift the freeze now. "
        "If you have papers that show where the money came from, please take them to your bank.",
        "banglish": "Apnar onurodh bank record er sathe milie dekhechi, ekhon freeze tola "
        "jacche na. Taka kotha theke esheche tar kagoj thakle apnar bank e niye jan.",
        "bn": "আপনার অনুরোধ ব্যাংকের রেকর্ডের সঙ্গে মিলিয়ে দেখেছি, এখন ফ্রিজ তোলা যাচ্ছে না। টাকা "
        "কোথা থেকে এসেছে তার কাগজ থাকলে আপনার ব্যাংকে নিয়ে যান।",
    },
    Outcome.DUPLICATE: {
        "en": "Thank you. This payment is already being handled in an earlier report.",
        "banglish": "Dhonnobad. Ei payment ti age-i ekta report e dekha hocche.",
        "bn": "ধন্যবাদ। এই পেমেন্টটি আগের একটি রিপোর্টে দেখা হচ্ছে।",
    },
}

NON_OWNER_RECEIVED = {
    "en": "Your report has been received and is being acted on. For privacy, we can only "
    "discuss the account with its owner, who can contact their bank directly.",
    "banglish": "Apnar report peyechi ebong kaj cholche. Goponiyotar jonno account er bishoye "
    "shudhu malik er sathe kotha bola jay. Tini sorasori tar bank e jogajog korte paren.",
    "bn": "আপনার রিপোর্ট পেয়েছি এবং কাজ চলছে। গোপনীয়তার কারণে অ্যাকাউন্টের বিষয়ে শুধু মালিকের "
    "সঙ্গে কথা বলা যায়। তিনি সরাসরি তাঁর ব্যাংকে যোগাযোগ করতে পারেন।",
}

REPLIES = {
    "THANKS": {
        "en": "Thank you for your message. We are glad to help.",
        "banglish": "Apnar message er jonno dhonnobad. Sahajjo korte pere amra khushi.",
        "bn": "আপনার বার্তার জন্য ধন্যবাদ। সাহায্য করতে পেরে আমরা খুশি।",
    },
    "OTHER_PERSON_INFO": {
        "en": "We can only talk about an account with the person who owns it. They can ask us "
        "themselves, through their own bank.",
        "banglish": "Account er bishoye shudhu malik er sathe kotha bola jay. Tini nijer bank er "
        "maddhome amader jiggesh korte paren.",
        "bn": "অ্যাকাউন্টের বিষয়ে শুধু মালিকের সঙ্গে কথা বলা যায়। তিনি নিজের ব্যাংকের মাধ্যমে "
        "আমাদের জিজ্ঞেস করতে পারেন।",
    },
    "LEGAL_OR_ACCOUNT_STATUS": {
        "en": "This is handled by the bank itself, not by our fraud service. For a court order, "
        "the court sends it to the bank's legal office. For a deceased customer, dormant account "
        "or blocked card, please contact the bank, which will list the papers it needs.",
        "banglish": "Eta bank nije dekhe, amader fraud service na. Court order hole court sorasori "
        "bank er legal office e pathay. Mrito grahok, dormant account ba card block hole bank e "
        "jogajog korun, tara proyojoniyo kagojer talika dibe.",
        "bn": "এটি ব্যাংক নিজে দেখে, আমাদের ফ্রড সেবা নয়। আদালতের আদেশ হলে আদালত সরাসরি ব্যাংকের "
        "লিগ্যাল অফিসে পাঠায়। মৃত গ্রাহক, নিষ্ক্রিয় অ্যাকাউন্ট বা কার্ড ব্লক হলে ব্যাংকে যোগাযোগ "
        "করুন, তারা প্রয়োজনীয় কাগজের তালিকা দেবে।",
    },
    "QUESTION": {
        "en": "Thank you for your question. We have passed it to your bank, which will answer "
        "you shortly.",
        "banglish": "Apnar proshner jonno dhonnobad. Amra eta apnar bank e pathiyechi, tara "
        "shighroi uttor dibe.",
        "bn": "আপনার প্রশ্নের জন্য ধন্যবাদ। আমরা এটি আপনার ব্যাংকে পাঠিয়েছি, তারা শিগগির উত্তর দেবে।",
    },
    "RELEASE_RECEIVED": {
        "en": "We have received your request about the frozen money and are checking it against "
        "the bank records. The freeze stays in place until the check is complete.",
        "banglish": "Freeze kora taka niye apnar onurodh peyechi, bank record er sathe milie "
        "dekhchi. Check shesh na hoya porjonto freeze thakbe.",
        "bn": "ফ্রিজ করা টাকা নিয়ে আপনার অনুরোধ পেয়েছি, ব্যাংকের রেকর্ডের সঙ্গে মিলিয়ে দেখছি। "
        "যাচাই শেষ না হওয়া পর্যন্ত ফ্রিজ থাকবে।",
    },
    "NO_FREEZE": {
        "en": "We found no active freeze on your own accounts. If money is held for another "
        "reason, please contact your bank.",
        "banglish": "Apnar nijer account e kono chalu freeze paini. Onno karone taka atke thakle "
        "apnar bank e jogajog korun.",
        "bn": "আপনার নিজের অ্যাকাউন্টে কোনো চালু ফ্রিজ পাইনি। অন্য কারণে টাকা আটকে থাকলে আপনার ব্যাংকে যোগাযোগ করুন।",
    },
    "BALANCE": {
        "en": "The balance of your account {account} is {balance} Tk.",
        "banglish": "Apnar account {account} e balance {balance} Tk.",
        "bn": "আপনার অ্যাকাউন্ট {account}-এ ব্যালেন্স {balance} টাকা।",
    },
    "SPAM": {
        "en": "Thank you for writing. If you need help with a payment, please tell us what "
        "happened.",
        "banglish": "Likhar jonno dhonnobad. Kono payment niye sahajjo lagle ki hoyeche janan.",
        "bn": "লেখার জন্য ধন্যবাদ। কোনো পেমেন্ট নিয়ে সাহায্য লাগলে কী হয়েছে জানান।",
    },
}


def pick(table: dict, language: str) -> str:
    return table.get(language) or table["en"]


def caller_message(outcome: str, language: str, *, frozen: int, stolen: int) -> str:
    return pick(CALLER[Outcome(outcome)], language).format(
        frozen=f"{frozen:,}", stolen=f"{stolen:,}"
    )


def reply_for(kind: str, language: str) -> str:
    return pick(REPLIES.get(kind, REPLIES["SPAM"]), language)
