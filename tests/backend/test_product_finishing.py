"""Product identity and finishing names. Roll back every database change."""

import os
from unittest import TestCase, main
from uuid import uuid4

from pydantic import ValidationError

from core.database import SessionLocal
from core.schema_registry import registered_schema
from modules.engineering import api
from modules.errors import DomainError
from schemas.engineering import (
    CreateFinishingPayload, CreateProductPayload, CreateVersionPayload,
    ProductDetailEnvelope, UpdateProductPayload,
)


class ProductFinishingTests(TestCase):
    def setUp(self):
        self.code = "F" + uuid4().hex[:12]
        self.product = dict(
            product_code=self.code, product_name="搭扣", finishing_code="B", version="01",
            bom_items=[dict(part_code=self.code + "-01", part_name="主体", usage_quantity=2)],
        )
        self.copy = dict(finishing_code="C", source_finishing_code="B", source_version="01")

    def test_name_required(self):
        for contract, fields in (
            (CreateProductPayload, self.product),
            (CreateFinishingPayload, dict(self.copy, expected_revision=1)),
        ):
            for extra in ({}, {"finishing_name": "  "}, {"finishing_name": "黑" * 101}):
                with self.subTest(contract=contract.__name__, extra=extra), self.assertRaises(ValidationError):
                    contract(**fields, **extra)
            self.assertEqual(contract(**fields, finishing_name=" 哑光黑 ").finishing_name, "哑光黑")

    def test_finishing_scope_and_search(self):
        registered_schema()
        with SessionLocal() as session:
            url = session.get_bind().url
            if os.getenv("APP_ENV") != "development" or (url.host, url.database) != ("db", "zzmes"):
                self.fail("Requires the local Docker development database")
            # Session.close rolls back on success and on assertion failures.
            first = api.create_rebuilt_product(
                session, CreateProductPayload(**self.product, finishing_name="哑光黑"),
                missing_customer_codes=lambda codes: set(),
            )["data"]
            second = api.create_rebuilt_version(session, self.code, "B", CreateVersionPayload(
                expected_revision=first["revision"], version="02", source_version="01",
            ))["data"]
            other = api.create_rebuilt_finishing(session, self.code, CreateFinishingPayload(
                **self.copy, expected_revision=second["revision"], finishing_name="哑光黑",
            ))["data"]
            with self.assertRaises(DomainError) as duplicate:
                api.create_rebuilt_finishing(session, self.code, CreateFinishingPayload(
                    **self.copy, expected_revision=other["revision"], finishing_name="亮银",
                ))
            self.assertEqual(duplicate.exception.status_code, 409)
            rename = UpdateProductPayload(
                expected_revision=other["revision"], product_name="搭扣", finishing_name="亮银",
            )
            with self.assertRaises(DomainError) as locked:
                api.update_rebuilt_product(session, self.code, "B", "01", rename, product_in_use=lambda _: True)
            self.assertEqual(locked.exception.code, "product_info_locked")
            api.update_rebuilt_product(session, self.code, "B", "01", rename, product_in_use=lambda _: False)
            session.expire_all()
            versions = api.list_rebuilt_versions(session, self.code)["data"]
            self.assertEqual([(v["finishing_code"], v["version"], v["finishing_name"]) for v in versions],
                             [("B", "01", "亮银"), ("B", "02", "亮银"), ("C", "01", "哑光黑")])
            detail = ProductDetailEnvelope.model_validate(api.get_rebuilt_product(session, self.code, "B", "02"))
            self.assertEqual(detail.data.finishing_name, "亮银")
            self.assertEqual(detail.data.bom_items[0].usage_quantity, 2)
            result = api.list_rebuilt_products(session, product_code=self.code, search="亮银", limit=1, offset=1)
            self.assertEqual(result["total"], 2)
            self.assertEqual(result["data"][0]["version"], "02")
            self.assertEqual(result["data"][0]["finishing_name"], "亮银")


if __name__ == "__main__":
    main()
