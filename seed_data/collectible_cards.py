from dataclasses import dataclass


@dataclass(frozen=True)
class CardSeed:
    id: str
    name: str
    category: str
    slot: str | None
    target_value: str


PET_CARDS: list[CardSeed] = [
    CardSeed("pet_dragon", "Shenron Dragon Card", "PET", None, "dragon"),
    CardSeed("pet_owl", "Astral Owl Card", "PET", None, "owl"),
    CardSeed("pet_kitty", "Cyber Kitty Card", "PET", None, "kitty"),
    CardSeed("pet_shiba", "Pixel Shiba Card", "PET", None, "shiba"),
    CardSeed("pet_fox", "Kitsune Fox Card", "PET", None, "fox"),
]

USER_SKIN_CARDS: list[CardSeed] = [
    CardSeed("aura:sparkles", "Astral Sparkles Aura", "SKIN", "aura", "sparkles"),
    CardSeed("accessory:blush", "Rosy Anime Blush", "SKIN", "accessory", "blush"),
    CardSeed("accessory:earring", "Cyber Gold Earring", "SKIN", "accessory", "earring"),
    CardSeed("facialHair:lightBeard", "Designer Trim Light Beard", "SKIN", "facialHair", "lightBeard"),
    CardSeed("glasses:vrVisor", "Holo-Matrix VR Visor", "SKIN", "glasses", "vrVisor"),
    CardSeed("glasses:retroRound", "Steampunk Round Specs", "SKIN", "glasses", "retroRound"),
    CardSeed("glasses:pixelShades", "Thug 8-Bit Pixel Shades", "SKIN", "glasses", "pixelShades"),
    CardSeed("headwear:headphones", "DJ Studio Beats Headphones", "SKIN", "headwear", "headphones"),
    CardSeed("headwear:bandana", "Shinobi Forehead Bandana", "SKIN", "headwear", "bandana"),
    CardSeed("headwear:beanie", "Slouchy Urban Beanie", "SKIN", "headwear", "beanie"),
    CardSeed("headwear:trainerCap", "Championship Trainer Cap", "SKIN", "headwear", "trainerCap"),
    CardSeed("hairStyle:spiky", "Cyber Spiky Hair", "SKIN", "hairStyle", "spiky"),
    CardSeed("hairStyle:messy", "Windblown Anime Messy Hair", "SKIN", "hairStyle", "messy"),
    CardSeed("hairStyle:sidePart", "Executive Side Part Hair", "SKIN", "hairStyle", "sidePart"),
    CardSeed("hairStyle:curly", "Retro Afro Curls", "SKIN", "hairStyle", "curly"),
    CardSeed("hairStyle:buzz", "Tactical Buzz Cut", "SKIN", "hairStyle", "buzz"),
    CardSeed("hairColor:silver", "Platinum Silver Dye", "SKIN", "hairColor", "silver"),
    CardSeed("hairColor:fireRed", "Crimson Fire Dye", "SKIN", "hairColor", "fireRed"),
    CardSeed("hairColor:emerald", "Emerald Matrix Dye", "SKIN", "hairColor", "emerald"),
    CardSeed("hairColor:golden", "Electric Gold Dye", "SKIN", "hairColor", "golden"),
    CardSeed("hairColor:black", "Obsidian Black Dye", "SKIN", "hairColor", "black"),
    CardSeed("eyes:wink", "Playful Starlight Wink", "SKIN", "eyes", "wink"),
    CardSeed("eyes:focused", "Deep Focus Eyes", "SKIN", "eyes", "focused"),
    CardSeed("eyes:cool", "Lidded Chill Eyes", "SKIN", "eyes", "cool"),
    CardSeed("eyeColor:crimson", "Ruby Crimson Iris", "SKIN", "eyeColor", "crimson"),
    CardSeed("eyeColor:emerald", "Jade Emerald Iris", "SKIN", "eyeColor", "emerald"),
    CardSeed("eyeColor:amber", "Dragon Amber Iris", "SKIN", "eyeColor", "amber"),
    CardSeed("facialHair:beard", "Grand Sage Beard", "SKIN", "facialHair", "beard"),
    CardSeed("facialHair:mustache", "Vintage Gentleman Stache", "SKIN", "facialHair", "mustache"),
    CardSeed("skinTone:deepBronze", "Radiant Deep Bronze Tone", "SKIN", "skinTone", "deepBronze"),
    CardSeed("background:purple", "Royal Nebula Cosmic Backdrop", "SKIN", "background", "purple"),
    CardSeed("background:sunset", "Cyberpunk Sunset Backdrop", "SKIN", "background", "sunset"),
]
