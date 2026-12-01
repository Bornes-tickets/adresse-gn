import unittest

from addresses.establishment_rules import (
    EstablishmentValidationError as Err,
    normalize_day_value,
    normalize_opening_hours,
    normalize_phone,
    validate_establishment_payload as validate,
)


class DayValues(unittest.TestCase):
    def test_canonical_forms(self):
        self.assertEqual(normalize_day_value("8h-20h30"), "08:00-20:30")
        self.assertEqual(normalize_day_value("08:00 – 12:00, 15:00-19:00"), "08:00-12:00,15:00-19:00")
        self.assertEqual(normalize_day_value("24/7"), "24/7")
        self.assertEqual(normalize_day_value("00:00-24:00"), "24/7")
        self.assertEqual(normalize_day_value("Fermé"), "closed")
        self.assertEqual(normalize_day_value("18:00-02:00"), "18:00-02:00")  # apres minuit

    def test_rejects(self):
        for bad in ("", "abc", "25:00-26:00", "08:00-08:00", "08:60-09:00", "8-9-10", "08:00-12:00,1-2,3-4,5-6", 5, None):
            with self.assertRaises(Err, msg=repr(bad)):
                normalize_day_value(bad)


class OpeningHours(unittest.TestCase):
    def test_week(self):
        out = normalize_opening_hours({"Mon": "8h-20h", "sun": "closed"})
        self.assertEqual(out, {"mon": "08:00-20:00", "sun": "closed"})

    def test_generic_key_only_247(self):
        self.assertEqual(normalize_opening_hours({"reception": "24/7"}), {"reception": "24/7"})
        with self.assertRaises(Err):
            normalize_opening_hours({"reception": "08:00-20:00"})

    def test_unknown_day_and_types(self):
        with self.assertRaises(Err):
            normalize_opening_hours({"lundi": "08:00-20:00"})
        with self.assertRaises(Err):
            normalize_opening_hours(["08:00-20:00"])
        self.assertIsNone(normalize_opening_hours(None))
        self.assertIsNone(normalize_opening_hours({}))


class Phone(unittest.TestCase):
    def test_normalisation(self):
        self.assertEqual(normalize_phone("620 00 00 03"), "+224620000003")
        self.assertEqual(normalize_phone("+224 620-00-00-03"), "+224620000003")
        self.assertEqual(normalize_phone("224620000003"), "+224620000003")
        self.assertEqual(normalize_phone("00224620000003"), "+224620000003")
        self.assertIsNone(normalize_phone("  "))
        self.assertIsNone(normalize_phone(None))
        with self.assertRaises(Err):
            normalize_phone("12ab")


class Payload(unittest.TestCase):
    def test_only_provided_fields(self):
        self.assertEqual(validate({"phone": "620000003"}, require_name=False), {"phone": "+224620000003"})

    def test_name_rules(self):
        with self.assertRaises(Err):
            validate({"phone": "620000003"}, require_name=True)
        with self.assertRaises(Err):
            validate({"business_name": "A"}, require_name=False)
        self.assertEqual(validate({"business_name": "  Pharmacie X "}, require_name=True), {"business_name": "Pharmacie X"})

    def test_unknown_and_empty(self):
        with self.assertRaises(Err):
            validate({"visibility": "public"}, require_name=False)
        with self.assertRaises(Err):
            validate({}, require_name=False)

    def test_description_and_cover(self):
        self.assertEqual(validate({"description": "  "}, require_name=False), {"description": None})
        with self.assertRaises(Err):
            validate({"description": "x" * 1001}, require_name=False)
        with self.assertRaises(Err):
            validate({"cover_url": "http://exemple.com/a.jpg"}, require_name=False)
        self.assertEqual(validate({"cover_url": "https://exemple.com/a.jpg"}, require_name=False), {"cover_url": "https://exemple.com/a.jpg"})


if __name__ == "__main__":
    unittest.main()


class PlanRights(unittest.TestCase):
    def test_residential_has_no_sheet(self):
        from addresses.establishment_rules import EstablishmentPlanError, ensure_plan_allows
        base = ["address_number", "qr_code", "gps_location"]
        for fields in ({"business_name": "X"}, {"phone": None}, {"opening_hours": None}, {"description": "x"}):
            with self.assertRaises(EstablishmentPlanError):
                ensure_plan_allows(fields, base)

    def test_pro_basic_and_plus(self):
        from addresses.establishment_rules import EstablishmentPlanError, ensure_plan_allows, plan_rights
        basic = ["business_profile"]
        ensure_plan_allows({"business_name": "X", "phone": "+224620000003", "opening_hours": {"mon": "08:00-20:00"}}, basic)
        with self.assertRaises(EstablishmentPlanError):
            ensure_plan_allows({"description": "texte"}, basic)
        with self.assertRaises(EstablishmentPlanError):
            ensure_plan_allows({"business_name": "X", "cover_url": "https://a.b/c.jpg"}, basic)
        plus = ["business_profile", "business_media_hours"]
        ensure_plan_allows({"business_name": "X", "description": "texte", "cover_url": None}, plus)
        self.assertEqual(plan_rights(plus), {"can_edit_profile": True, "can_edit_media": True})
        self.assertEqual(plan_rights(basic), {"can_edit_profile": True, "can_edit_media": False})
        self.assertEqual(plan_rights([]), {"can_edit_profile": False, "can_edit_media": False})

class PlanLimits(unittest.TestCase):
    def test_limits_and_content(self):
        from addresses.establishment_rules import EstablishmentPlanError, ensure_content_allowed, fiche_limits
        basic = ["business_profile"]
        plus = ["business_profile", "business_media_hours"]
        self.assertEqual(fiche_limits(basic), {"max_offers": 10, "max_photos": 10})
        self.assertEqual(fiche_limits(plus), {"max_offers": None, "max_photos": None})
        ensure_content_allowed(basic, kind="offer", current_count=9)
        with self.assertRaises(EstablishmentPlanError):
            ensure_content_allowed(basic, kind="offer", current_count=10)
        with self.assertRaises(EstablishmentPlanError):
            ensure_content_allowed(basic, kind="photo", current_count=10)
        ensure_content_allowed(plus, kind="photo", current_count=29)
        with self.assertRaises(EstablishmentPlanError):
            ensure_content_allowed(["address_number"], kind="offer", current_count=0)

