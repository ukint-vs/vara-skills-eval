# Deferred Execution Notes

- Future work is scheduled with delayed messages, including self-messages.
- Delayed execution depends on enough gas remaining for the future message.
- Reservation-backed sends keep gas available across blocks through a `ReservationId`.
