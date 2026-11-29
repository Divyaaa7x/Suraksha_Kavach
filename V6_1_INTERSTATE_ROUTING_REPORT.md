# V6.1 Interstate Routing Report

The combined TG+AP graph has been generated and its SQLite integrity checks pass. A real coordinate route probe Hyderabad→Vijayawada snapped but returned `NO_ROUTE` after 4 expansions; this is a failed route, not proof of state connectivity. The other requested inter-state routes (Hyderabad→Guntur/Visakhapatnam/Kurnool/Tirupati/Nellore, Khammam→Rajamahendravaram, Warangal→Vijayawada, Suryapet→Vijayawada) are unverified. No route should be represented as crossing a state boundary until route geometry and end-to-end behavior are validated.
