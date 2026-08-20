from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class AvatarAssetSeed:
    slot: str
    slug: str
    name: str
    tier: str = "FREE"
    required_value: int = 0
    color_channel: Optional[str] = None


seed_avatar_assets: list[AvatarAssetSeed] = [
    # Head Shape
    AvatarAssetSeed("headShape", "classic", "Classic Head", "FREE", 0),
    AvatarAssetSeed("headShape", "round", "Round Head", "FREE", 0),
    AvatarAssetSeed("headShape", "square", "Square Head", "FREE", 0),
    
    # Skin Tone
    AvatarAssetSeed("skinTone", "peach", "Peach", "FREE", 0, "skinTone"),
    AvatarAssetSeed("skinTone", "light", "Light", "FREE", 0, "skinTone"),
    AvatarAssetSeed("skinTone", "tan", "Tan", "FREE", 0, "skinTone"),
    AvatarAssetSeed("skinTone", "warmBrown", "Warm Brown", "FREE", 0, "skinTone"),
    AvatarAssetSeed("skinTone", "deepBronze", "Deep Bronze", "FREE", 0, "skinTone"),
    AvatarAssetSeed("skinTone", "mysticSlate", "Mystic Slate", "LEVEL", 3, "skinTone"),
    
    # Hair Style
    AvatarAssetSeed("hairStyle", "trainer", "Classic Trainer", "FREE", 0),
    AvatarAssetSeed("hairStyle", "spiky", "Spiky Anime", "FREE", 0),
    AvatarAssetSeed("hairStyle", "messy", "Tousled Messy", "FREE", 0),
    AvatarAssetSeed("hairStyle", "sidePart", "Side Part", "FREE", 0),
    AvatarAssetSeed("hairStyle", "curly", "Curls", "FREE", 0),
    AvatarAssetSeed("hairStyle", "buzz", "Buzz Cut", "FREE", 0),
    
    # Hair Color
    AvatarAssetSeed("hairColor", "brown", "Classic Brown", "FREE", 0, "hairColor"),
    AvatarAssetSeed("hairColor", "black", "Obsidian Black", "FREE", 0, "hairColor"),
    AvatarAssetSeed("hairColor", "golden", "Electric Gold", "FREE", 0, "hairColor"),
    AvatarAssetSeed("hairColor", "fireRed", "Crimson Fire", "FREE", 0, "hairColor"),
    AvatarAssetSeed("hairColor", "emerald", "Emerald Green", "LEVEL", 2, "hairColor"),
    AvatarAssetSeed("hairColor", "silver", "Silver Platinum", "LEVEL", 5, "hairColor"),
    
    # Eyes
    AvatarAssetSeed("eyes", "trainer", "Keen Eyes", "FREE", 0),
    AvatarAssetSeed("eyes", "focused", "Focused Gaze", "FREE", 0),
    AvatarAssetSeed("eyes", "happy", "Joyful Arc", "FREE", 0),
    AvatarAssetSeed("eyes", "cool", "Cool Glance", "FREE", 0),
    AvatarAssetSeed("eyes", "wink", "Playful Wink", "FREE", 0),
    
    # Eye Color
    AvatarAssetSeed("eyeColor", "dark", "Onyx Dark", "FREE", 0, "eyeColor"),
    AvatarAssetSeed("eyeColor", "darkBrown", "Dark Brown", "FREE", 0, "eyeColor"),
    AvatarAssetSeed("eyeColor", "oceanBlue", "Ocean Blue", "FREE", 0, "eyeColor"),
    AvatarAssetSeed("eyeColor", "amber", "Amber Gold", "FREE", 0, "eyeColor"),
    AvatarAssetSeed("eyeColor", "emerald", "Emerald Green", "FREE", 0, "eyeColor"),
    AvatarAssetSeed("eyeColor", "crimson", "Crimson Flare", "LEVEL", 4, "eyeColor"),
    
    # Eyebrows
    AvatarAssetSeed("eyebrows", "neutral", "Neutral Brows", "FREE", 0),
    AvatarAssetSeed("eyebrows", "intense", "Intense Brows", "FREE", 0),
    AvatarAssetSeed("eyebrows", "raised", "Raised Brows", "FREE", 0),
    AvatarAssetSeed("eyebrows", "soft", "Soft Brows", "FREE", 0),
    
    # Mouth
    AvatarAssetSeed("mouth", "smile", "Smile", "FREE", 0),
    AvatarAssetSeed("mouth", "smirk", "Smirk", "FREE", 0),
    AvatarAssetSeed("mouth", "grin", "Grin", "FREE", 0),
    AvatarAssetSeed("mouth", "neutral", "Neutral", "FREE", 0),
    
    # Facial Hair
    AvatarAssetSeed("facialHair", "none", "Clean Shave", "FREE", 0),
    AvatarAssetSeed("facialHair", "stubble", "5 O'Clock Stubble", "FREE", 0),
    AvatarAssetSeed("facialHair", "mustache", "Classic Mustache", "FREE", 0),
    AvatarAssetSeed("facialHair", "lightBeard", "Light Beard", "FREE", 0),
    AvatarAssetSeed("facialHair", "beard", "Full Wrap Beard", "FREE", 0),
    
    # Headwear
    AvatarAssetSeed("headwear", "none", "None", "FREE", 0),
    AvatarAssetSeed("headwear", "trainerCap", "Trainer Cap", "FREE", 0),
    AvatarAssetSeed("headwear", "beanie", "Knit Beanie", "FREE", 0),
    AvatarAssetSeed("headwear", "headphones", "DJ Headset", "LEVEL", 5),
    AvatarAssetSeed("headwear", "bandana", "Ninja Bandana", "STREAK", 7),
    
    # Headwear Color
    AvatarAssetSeed("headwearColor", "red", "Red", "FREE", 0, "headwearColor"),
    AvatarAssetSeed("headwearColor", "blue", "Blue", "FREE", 0, "headwearColor"),
    AvatarAssetSeed("headwearColor", "black", "Black", "FREE", 0, "headwearColor"),
    AvatarAssetSeed("headwearColor", "white", "White", "FREE", 0, "headwearColor"),
    AvatarAssetSeed("headwearColor", "gold", "Royal Gold", "PREMIUM", 0, "headwearColor"),
    
    # Glasses
    AvatarAssetSeed("glasses", "none", "None", "FREE", 0),
    AvatarAssetSeed("glasses", "pixelShades", "8-Bit Shades", "FREE", 0),
    AvatarAssetSeed("glasses", "retroRound", "Retro Round", "FREE", 0),
    AvatarAssetSeed("glasses", "vrVisor", "Cyberpunk Visor", "LEVEL", 8),
    
    # Glasses Color
    AvatarAssetSeed("glassesColor", "black", "Black", "FREE", 0, "glassesColor"),
    AvatarAssetSeed("glassesColor", "gold", "Gold", "FREE", 0, "glassesColor"),
    AvatarAssetSeed("glassesColor", "neon", "Neon Cyan", "LEVEL", 3, "glassesColor"),
    
    # Accessory
    AvatarAssetSeed("accessory", "none", "None", "FREE", 0),
    AvatarAssetSeed("accessory", "blush", "Anime Blush", "FREE", 0),
    AvatarAssetSeed("accessory", "earring", "Gold Earring", "FREE", 0),
    AvatarAssetSeed("accessory", "freckles", "Freckles", "FREE", 0),
    
    # Background
    AvatarAssetSeed("background", "none", "Transparent (No BG)", "FREE", 0),
    AvatarAssetSeed("background", "emerald", "Emerald Forest", "FREE", 0),
    AvatarAssetSeed("background", "ocean", "Deep Ocean", "FREE", 0),
    AvatarAssetSeed("background", "sunset", "Warm Sunset", "FREE", 0),
    AvatarAssetSeed("background", "purple", "Midnight Purple", "FREE", 0),
    AvatarAssetSeed("background", "dark", "Onyx Dark", "FREE", 0),
    AvatarAssetSeed("background", "slate", "Mystic Slate", "FREE", 0),
    
    # Aura
    AvatarAssetSeed("aura", "none", "None", "FREE", 0),
    AvatarAssetSeed("aura", "sparkles", "Sparkles Aura", "STREAK", 14),
]
