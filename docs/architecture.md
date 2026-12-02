# ShareMeal architecture notes

## Bounded contexts

- Identity: one user table, exactly three roles (`donor`, `ngo`, `volunteer`); every protected API endpoint enforces the role server-side.
- Donation: donor-owned listing, freshness fields, eligibility assessment and lifecycle status.
- NGO demand: food requirements, donation discovery, NGO-specific declines and partial allocations.
- Logistics: one volunteer assignment per booked donation; auto-dispatch selects an available volunteer without an active job. If it cannot, the task stays in the volunteer queue and eligible volunteers receive a pickup notification; a task returned after an issue is announced the same way.
- Intelligence: eligibility rules, explainable weighted matching, category NLP and demand forecasting.
- Impact: counts completed donations and portions only after NGO receipt confirmation.

## State flow

`published → eligible → booked → volunteer_assigned → collected → delivered → completed`

Exception states include `review`, `expired`, `cancelled` and assignment `issue`. `completed` is only set by the receiving NGO's confirmation endpoint.

## Security boundaries

- Passwords are Argon2 hashes; JWT carries user id and role.
- Donor endpoints expose only the authenticated donor's own records.
- Donation detail requests are limited to the donor, the relevant NGO, and the assigned volunteer.
- NGO endpoints scope bookings, requirements, assignments and receipt confirmation to that NGO.
- Volunteer endpoints scope pickup/delivery changes to the assigned volunteer.
- Notification queries are scoped to the signed-in user; queued pickup alerts go only to eligible volunteers.
- No administrator role or administrator endpoints are included.

## ML lifecycle

The application deliberately starts with transparent fallbacks. Category labels come from donor-selected categories. Demand observations come from NGO requirements. No synthetic records or made-up accuracy scores are inserted. Model training starts only after configured minimum sample sizes are met.
