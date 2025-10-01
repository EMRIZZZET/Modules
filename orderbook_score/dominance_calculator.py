#dominance_calculator.py
def calculate_dominance(bids, asks):
    bid_volume = sum([price_level[1] for price_level in bids])
    ask_volume = sum([price_level[1] for price_level in asks])

    if bid_volume + ask_volume == 0:
        return 0.0  # bölünme hatası engellenir

    dominance = (bid_volume - ask_volume) / (bid_volume + ask_volume)
    return dominance
