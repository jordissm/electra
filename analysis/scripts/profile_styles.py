"""Cross-section profile IDs and plotting styles used by CLAS and HERMES Fig. 2."""

# In legend order, down the left column and then the right.
PROFILE_STYLES = {
    "000004": ("Mean", "green", "-"),
    "000005": ("Early-time", "red", (0, (6, 2))),
    "000000": ("Late-time", "blue", ":"),
    "000001": ("Profile A", "#9900fa", (0, (4, 2, 1, 2, 1, 2))),
    "000002": ("Profile B", "#fedf08", "-."),
    "000003": ("Profile C", "darkorange", "--"),
}

OPTIONAL_PROFILE_IDS = {"000001", "000002", "000003"}
