"""Target Reviews Scraper: quickstart.

    export SCRAPIER_API_KEY=sk_live_...
    python examples/quickstart.py
"""
from scrapier_target_reviews import TargetReviews

client = TargetReviews()  # reads SCRAPIER_API_KEY

url = "https://www.target.com/p/-/A-92148487"
print(client.summary(url))      # distribution, totals, counts

for review in client.iter_reviews(url, verified_only=True,
                                   max_items=200):
    if review["incentivized"] or review["syndicated"]:
        continue
    print(review["rating"], review["text"][:70])
