import unittest

from addresses.establishment_rules import (
    EstablishmentPlanError,
    EstablishmentValidationError as Err,
    ensure_plan_allows,
    validate_establishment_payload as validate,
)
from addresses.fiche_rules import (
    check_photo_upload,
    short_name,
    validate_offer,
    validate_photo_meta,
    validate_review,
)


class Extras(unittest.TestCase):
    def test_contacts_and_amenities(self):
        out = validate({"whatsapp": "620 00 00 00", "email": "Contact@Hotel.GN", "website": "https://hotel.gn",
                        "languages": ["fr", "en", "fr"], "payment_methods": ["orange_money"],
                        "amenities": ["wifi", "piscine"], "price_range": 3}, require_name=False)
        self.assertEqual(out["email"], "contact@hotel.gn")
        self.assertEqual(out["languages"], ["fr", "en"])
        self.assertTrue(out["whatsapp"].startswith("+224"))

    def test_rejects(self):
        for bad in ({"email": "x"}, {"website": "ftp://x"}, {"amenities": ["jacuzzi"]}, {"price_range": 5},
                    {"price_range": True}, {"languages": "fr"}):
            with self.assertRaises(Err, msg=repr(bad)):
                validate(bad, require_name=False)

    def test_plan_gating(self):
        with self.assertRaises(EstablishmentPlanError):
            ensure_plan_allows({"amenities"}, ["business_profile"])
        ensure_plan_allows({"whatsapp"}, ["business_profile"])
        ensure_plan_allows({"amenities"}, ["business_profile", "business_media_hours"])


class Offers(unittest.TestCase):
    def test_valid(self):
        o = validate_offer({"kind": "room", "label": " Chambre double ", "price_amount": 450000, "price_unit": "/nuit",
                            "capacity": 2})
        self.assertEqual(o["label"], "Chambre double")

    def test_rejects(self):
        for bad in ({"label": "x"}, {"label": "Ok", "price_amount": -1}, {"label": "Ok", "price_amount": 1.5},
                    {"label": "Ok", "kind": "suite"}, {"label": "Ok", "capacity": 0}, {"label": "Ok", "foo": 1}, []):
            with self.assertRaises(Err, msg=repr(bad)):
                validate_offer(bad)

    def test_partial(self):
        self.assertEqual(validate_offer({"is_active": False}, partial=True), {"is_active": False})


class Comforts(unittest.TestCase):
    def test_offer_amenities(self):
        o = validate_offer({"label": "Chambre", "amenities": ["wifi", "balcon", "wifi"]})
        self.assertEqual(o["amenities"], ["wifi", "balcon"])
        with self.assertRaises(Err):
            validate_offer({"label": "Chambre", "amenities": ["jacuzzi"]})

    def test_check_times(self):
        out = validate({"check_in": "14h", "check_out": "11:30"}, require_name=False)
        self.assertEqual((out["check_in"], out["check_out"]), ("14:00", "11:30"))
        self.assertIsNone(validate({"check_in": ""}, require_name=False)["check_in"])
        for bad in ("25:00", "abc", "12:75", 5):
            with self.assertRaises(Err, msg=repr(bad)):
                validate({"check_in": bad}, require_name=False)


class PhotosReviews(unittest.TestCase):
    def test_upload_checks(self):
        self.assertEqual(check_photo_upload("image/jpeg", 1000), ".jpg")
        for ct, size in (("application/pdf", 10), ("image/gif", 10), ("image/png", 0), ("image/png", 6 * 1024 * 1024)):
            with self.assertRaises(Err):
                check_photo_upload(ct, size)

    def test_photo_meta(self):
        self.assertEqual(validate_photo_meta({"caption": " Vue mer "}), {"caption": "Vue mer"})
        with self.assertRaises(Err):
            validate_photo_meta({"offer_id": "pas-un-uuid"})

    def test_review(self):
        self.assertEqual(validate_review({"rating": 4, "comment": " Très bien "}), {"rating": 4, "comment": "Très bien"})
        self.assertIsNone(validate_review({"rating": 5})["comment"])
        for bad in ({"rating": 0}, {"rating": 6}, {"rating": "5"}, {"rating": True}, {"rating": 3, "comment": "x" * 1001}):
            with self.assertRaises(Err, msg=repr(bad)):
                validate_review(bad)

    def test_short_name(self):
        self.assertEqual(short_name("Mamadou Alpha Barry"), "Mamadou B.")
        self.assertEqual(short_name("Fatou"), "Fatou")
        self.assertEqual(short_name(None), "Utilisateur")


if __name__ == "__main__":
    unittest.main()
