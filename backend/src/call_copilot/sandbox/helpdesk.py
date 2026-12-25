"""The made-up company's help desk: service requests, and earlier calls and emails.

It is separate from the customers and orders, because those may come from a Shopify store instead of
our own tables. The help desk works with both. It only knows a customer's id.
"""

from uuid import UUID

from sqlalchemy import func, select

from call_copilot.database import Database
from call_copilot.directory import Contact, NewRequest, RequestStatus, ServiceRequest
from call_copilot.sandbox.tables import ContactRow, RequestRow


class HelpDesk:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def history(self, customer_id: int) -> tuple[list[ServiceRequest], list[Contact]]:
        """The customer's requests and earlier contact, both with the newest first."""
        requests = (
            select(RequestRow)
            .where(RequestRow.customer_id == customer_id)
            .order_by(RequestRow.opened_on.desc())
        )
        contacts = (
            select(ContactRow)
            .where(ContactRow.customer_id == customer_id)
            .order_by(ContactRow.happened_on.desc(), ContactRow.id.desc())
        )
        async with self._database.session() as session:
            return (
                [ServiceRequest.model_validate(row) for row in await session.scalars(requests)],
                [Contact.model_validate(row) for row in await session.scalars(contacts)],
            )

    async def file_request(self, customer_id: int, request: NewRequest, submission: UUID) -> str:
        """See `CustomerDirectory.file_request`."""
        async with self._database.begin() as session:
            known = select(RequestRow.reference).where(RequestRow.submission == submission)
            if reference := await session.scalar(known):
                return reference
            # The reference contains the row's number, so ask the database for the number first.
            next_number = select(func.nextval("company.requests_id_seq"))
            number = (await session.execute(next_number)).scalar_one()
            row = RequestRow(
                id=number,
                reference=f"RQ{3000 + number}",
                customer_id=customer_id,
                status=RequestStatus.OPEN,
                submission=submission,
                **request.model_dump(),
            )
            session.add(row)
            return row.reference

    async def log_contact(self, customer_id: int, contact: Contact, submission: UUID) -> None:
        """See `CustomerDirectory.log_contact`."""
        async with self._database.begin() as session:
            if not await session.scalar(
                select(ContactRow.id).where(ContactRow.submission == submission)
            ):
                row = ContactRow(
                    customer_id=customer_id, submission=submission, **contact.model_dump()
                )
                session.add(row)
