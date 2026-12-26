# Memo: what to do with night delivery

**To:** CFO and Head of Growth
**Based on:** 16 weeks of cleaned, delivered orders (3 Aug to 22 Nov 2026), 16 night stores across 4 cities

## Decision

Keep night delivery, but run it differently, and do not roll out free delivery.

1. Stop the free delivery offer and charge the ₹25 night fee to everyone.
2. Cut to 2 night stores per city instead of 4, starting with Gurugram and Hyderabad. Only add a store back where the existing ones are doing more than 37 orders a night.
3. If a city is still below break even 4 weeks after the change, close night delivery there.

Right now nights lose about ₹79,000 a week, roughly ₹41 lakh a year. With the fee back and 2 stores per city, I estimate they would make about ₹53,000 a week, assuming 85% of night customers keep ordering after the stores are merged.

## Evidence

**1. Night orders make money. The stores are what lose it.** A night order brings in ₹113.7 and costs ₹58 for the rider and ₹7 for packaging, leaving ₹48.7 (a day order leaves ₹97.2). The problem is the ₹2,300 each store costs per night. Spread across the orders, that is ₹70.2 per order, which pushes the result to minus ₹21.5. With the ₹25 fee, an order leaves ₹62, so a store needs 37 orders a night to break even. Bengaluru (45 a night) and Mumbai (40) are around that level, losing ₹1.8 and ₹9.4 per order today. Gurugram and Hyderabad get about 23 a night and lose ₹50.7 and ₹52.1 per order.

**2. Free delivery brings in orders but loses money, and the effect wears off.** 42,000 customers were split at random and the split checks out (sample ratio p = 0.34, cities and past ordering balanced). Free delivery increased night orders per customer by 14.9% (95% CI 10.0% to 19.7%). It did not get more people to try nights (+1.7%, not significant) and did not change basket size (+0.2%, not significant). Because we give up the fee on every night order, night margin per customer fell 31% (₹12.5, CI ₹10.8 to ₹14.2). For every 1,000 customers that is 97 extra orders against ₹18,700 in lost fees. The lift was 37% in week 1 and had gone by week 8, a fall of about 4.3 points a week (p = 0.002). That looks like people trying something new, not a lasting habit.

**3. People who order at night keep ordering at night, but it does not help the day business.** 85.7% of night customers ordered at night more than once. Their day ordering did not go up compared with other customers (a change of 0.007 fewer day orders a week, CI −0.014 to +0.001). In the experiment, free delivery moved day orders by only 1.0%, which is not significant. Nights are a useful service in their own right (16.9% of orders, 80% on time against 67% during the day), but they are not growing the rest of the business.

## Risks

**Merging stores could lose more customers or slow deliveries.** Fewer stores means longer rides, which puts the 10 minute promise at risk (nights are 80% on time today). I would try it in Gurugram and Hyderabad first and watch orders per store and on time % every week.

**The cost model is simple.** It assumes a flat ₹2,300 per store night, a flat 22% margin and fixed rider rates. If some night rider cost is actually fixed, the break even point changes. Refunds are also outside the margin as the brief defines it. Counting them, night margin drops to minus ₹34.4 per order, since 2.7% of night GMV gets refunded against 1.8% in the day.

**The test only ran for 8 weeks.** Free delivery's long term effect is probably close to zero, but we have not seen what happens when we take the perk away from people who have had it. Taking something away can cost more than never offering it.

**City figures are approximate.** Customer city comes from the customer table, while order city comes from the store, and the two do not always match.
