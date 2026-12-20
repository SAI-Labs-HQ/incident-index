def label(row):
    """Text block for one parcel label."""
    return "\n".join([row["name"], row["street"], f"{row['postcode']} {row['city']}", row["country"]])
