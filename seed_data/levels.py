from app.models.levels import Level, LevelCategory

seed_levels = [
    # STRAY
    Level(level_number=1, name="Wanderer", required_xp=0, level_category=LevelCategory.STRAY),
    Level(level_number=2, name="Nomad", required_xp=50, level_category=LevelCategory.STRAY),
    Level(level_number=3, name="Outcast", required_xp=100, level_category=LevelCategory.STRAY),

    # UNBLOODED
    Level(level_number=4, name="Initiate", required_xp=200, level_category=LevelCategory.UNBLOODED),
    Level(level_number=5, name="Novice", required_xp=300, level_category=LevelCategory.UNBLOODED),
    Level(level_number=6, name="Scout", required_xp=400, level_category=LevelCategory.UNBLOODED),

    # BLOODED
    Level(level_number=7, name="Hunter", required_xp=500, level_category=LevelCategory.BLOODED),
    Level(level_number=8, name="Warrior", required_xp=650, level_category=LevelCategory.BLOODED),
    Level(level_number=9, name="Champion", required_xp=800, level_category=LevelCategory.BLOODED),

    # VETERAN
    Level(level_number=10, name="Veteran", required_xp=1000, level_category=LevelCategory.VETERAN),
    Level(level_number=11, name="Sentinel", required_xp=1200, level_category=LevelCategory.VETERAN),
    Level(level_number=12, name="Guardian", required_xp=1400, level_category=LevelCategory.VETERAN),

    # ELITE
    Level(level_number=13, name="Elite", required_xp=1600, level_category=LevelCategory.ELITE),
    Level(level_number=14, name="Commander", required_xp=1850, level_category=LevelCategory.ELITE),
    Level(level_number=15, name="Warlord", required_xp=2100, level_category=LevelCategory.ELITE),

    # ALPHA
    Level(level_number=16, name="Alpha", required_xp=2400, level_category=LevelCategory.ALPHA),
    Level(level_number=17, name="Pack Leader", required_xp=2700, level_category=LevelCategory.ALPHA),
    Level(level_number=18, name="Chief", required_xp=3000, level_category=LevelCategory.ALPHA),

    # APEX
    Level(level_number=19, name="Apex", required_xp=3400, level_category=LevelCategory.APEX),
    Level(level_number=20, name="Predator", required_xp=3800, level_category=LevelCategory.APEX),
    Level(level_number=21, name="Slayer", required_xp=4200, level_category=LevelCategory.APEX),

    # OVERLORD
    Level(level_number=22, name="Overlord", required_xp=4700, level_category=LevelCategory.OVERLORD),
    Level(level_number=23, name="Conqueror", required_xp=5200, level_category=LevelCategory.OVERLORD),
    Level(level_number=24, name="Emperor", required_xp=5700, level_category=LevelCategory.OVERLORD),

    # ANCIENT
    Level(level_number=25, name="Ancient", required_xp=6300, level_category=LevelCategory.ANCIENT),
    Level(level_number=26, name="Sage", required_xp=6900, level_category=LevelCategory.ANCIENT),
    Level(level_number=27, name="Oracle", required_xp=7500, level_category=LevelCategory.ANCIENT),

    # TITAN
    Level(level_number=28, name="Titan", required_xp=8200, level_category=LevelCategory.TITAN),
    Level(level_number=29, name="Colossus", required_xp=8900, level_category=LevelCategory.TITAN),
    Level(level_number=30, name="Eternal", required_xp=9600, level_category=LevelCategory.TITAN),
]