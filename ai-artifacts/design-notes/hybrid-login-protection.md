# Login protection when Redis is down

**Question.** Login throttles count attempts in Redis. What happens when Redis is unreachable?

| Option | Behaviour during an outage | Problem |
|---|---|---|
| Fail closed | Refuse logins | Every user is locked out by an infrastructure fault |
| Fail open | Allow logins with no limit | Brute force is unlimited for the length of the outage |
| **Hybrid (chosen)** | Each process falls back to a local in-memory limiter; account lockout lives in the database | Effective limit is the rate times the number of containers |

**Why hybrid.** Users can still log in, and both protections stay on: the per-process limiter caps attempts per IP, and the database lockout caps attempts per account (5 failures in 15 minutes lock it for 15 minutes) no matter which IP or container they come from. The outage is logged at error level.

**Where.** `common/throttles.py` (`SafeThrottleMixin`), `common/middleware.py`, `accounts/lockout.py`. Tests T2-13 to T2-15 and T2-26.
