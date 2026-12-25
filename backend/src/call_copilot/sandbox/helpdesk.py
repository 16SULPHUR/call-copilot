"""The made-up company's help desk: service requests, and earlier calls and emails.

It is separate from the customers and orders, because those may come from a Shopify store instead of
our own tables. The help desk works with both. It only knows a customer's id.
"""

from datetime import date
from uuid import UUID

from sqlalchemy import func, select, update

from call_copilot.database import Database
from call_copilot.directory import Contact, NewRequest, OpenWork, RequestStatus, ServiceRequest
from call_copilot.sandbox.tables import ContactRow, RequestRow


class HelpDesk:
    def __init__(self, database: Database, workspace_id: int) -> None:
        self._database = database
        # Every query below must filter by this. It keeps the visitors of the demo apart.
        self._workspace = workspace_id

    async def history(self, customer_id: int) -> tuple[list[ServiceRequest], list[Contact]]:
        """The customer's requests and earlier contact, both with the newest first."""
        requests = (
            select(RequestRow)
            .where(RequestRow.workspace_id == self._workspace)
            .where(RequestRow.customer_id == customer_id)
            .order_by(RequestRow.opened_on.desc())
        )
        contacts = (
            select(ContactRow)
            .where(ContactRow.workspace_id == self._workspace)
            .where(ContactRow.customer_id == customer_id)
            .order_by(ContactRow.happened_on.desc(), ContactRow.id.desc())
        )
        async with self._database.session() as session:
            return (
                [ServiceRequest.model_validate(row) for row in await session.scalars(requests)],
                [Contact.model_validate(row) for row in await session.scalars(contacts)],
            )

    async def open_work(self, since: date) -> OpenWork:
        """See `CompanyDirectory.open_work`."""
        requests = select(RequestRow).where(
            RequestRow.workspace_id == self._workspace, RequestRow.status != RequestStatus.CLOSED
        )
        contacts = (
            select(ContactRow)
            .where(ContactRow.workspace_id == self._workspace, ContactRow.happened_on >= since)
            .order_by(ContactRow.happened_on.desc(), ContactRow.id.desc())
        )
        async with self._database.session() as session:
            return OpenWork(
                requests=[
                    (row.customer_id, ServiceRequest.model_validate(row))
                    for row in await session.scalars(requests)
                ],
                contacts=[
                    (row.customer_id, Contact.model_validate(row))
                    for row in await session.scalars(contacts)
                ],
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
                workspace_id=self._workspace,
                reference=f"RQ{3000 + number}",
                customer_id=customer_id,
                status=RequestStatus.OPEN,
                submission=submission,
                **request.model_dump(),
            )
            session.add(row)
            return row.reference

    async def close_request(self, reference: str, closed: bool) -> bool:
        """See `CompanyDirectory.close_request`."""
        change = (
            update(RequestRow)
            .where(RequestRow.workspace_id == self._workspace, RequestRow.reference == reference)
            .values(status=RequestStatus.CLOSED if closed else RequestStatus.OPEN)
            .returning(RequestRow.id)
        )
        async with self._database.begin() as session:
            return await session.scalar(change) is not None

    async def log_contact(self, customer_id: int, contact: Contact, submission: UUID) -> None:
        """See `CustomerDirectory.log_contact`."""
        async with self._database.begin() as session:
            if not await session.scalar(
                select(ContactRow.id).where(ContactRow.submission == submission)
            ):
                row = ContactRow(
                    workspace_id=self._workspace,
                    customer_id=customer_id,
                    submission=submission,
                    **contact.model_dump(exclude={"id"}),
                )
                session.add(row)

    async def keep_promise(self, contact_id: int, kept_on: date | None) -> bool:
        """See `CompanyDirectory.keep_promise`."""
        change = (
            update(ContactRow)
            .where(ContactRow.workspace_id == self._workspace, ContactRow.id == contact_id)
            .where(ContactRow.promise.is_not(None))
            .values(promise_kept_on=kept_on)
            .returning(ContactRow.id)
        )
        async with self._database.begin() as session:
            return await session.scalar(change) is not None


class WithHelpDesk:
    """For a company whose requests and contacts are in our help desk. It passes them on."""

    def __init__(self, help_desk: HelpDesk) -> None:
        self._help_desk = help_desk

    async def file_request(self, customer_id: int, request: NewRequest, submission: UUID) -> str:
        return await self._help_desk.file_request(customer_id, request, submission)

    async def log_contact(self, customer_id: int, contact: Contact, submission: UUID) -> None:
        await self._help_desk.log_contact(customer_id, contact, submission)

    async def open_work(self, since: date) -> OpenWork:
        return await self._help_desk.open_work(since)

    async def close_request(self, reference: str, closed: bool) -> bool:
        return await self._help_desk.close_request(reference, closed)

    async def keep_promise(self, contact_id: int, kept_on: date | None) -> bool:
        return await self._help_desk.keep_promise(contact_id, kept_on)
