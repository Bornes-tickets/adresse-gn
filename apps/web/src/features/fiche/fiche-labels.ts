// Libellés français des équipements, moyens de paiement et langues d'une fiche de lieu.
export const AMENITY_LABELS: Record<string, string> = {
  wifi: "Wi-Fi", climatisation: "Climatisation", parking: "Parking", restaurant: "Restaurant", piscine: "Piscine",
  groupe_electrogene: "Groupe électrogène", eau_chaude: "Eau chaude", petit_dejeuner: "Petit-déjeuner",
  salle_de_sport: "Salle de sport", navette: "Navette", securite_24h: "Sécurité 24h/24", accessible_pmr: "Accessible PMR",
  livraison: "Livraison", a_emporter: "À emporter", terrasse: "Terrasse", tv: "Télévision",
  salle_reunion: "Salle de réunion", ascenseur: "Ascenseur",
};
export const PAYMENT_LABELS: Record<string, string> = {
  especes: "Espèces", orange_money: "Orange Money", mtn_momo: "MTN MoMo", carte_bancaire: "Carte bancaire", virement: "Virement",
};
export const LANGUAGE_LABELS: Record<string, string> = {
  fr: "Français", en: "Anglais", ar: "Arabe", pular: "Pular", malinke: "Malinké", soussou: "Soussou",
};
export const PRICE_RANGE_LABELS = ["", "$", "$$", "$$$", "$$$$"];
export const ROOM_COMFORT_LABELS: Record<string, string> = {
  lit_king: "Lit king size", lit_double: "Lit double", lits_jumeaux: "Lits jumeaux", climatisation: "Climatisation",
  ventilateur: "Ventilateur", wifi: "Wi-Fi", tv: "Télévision", minibar: "Minibar", coffre_fort: "Coffre-fort",
  salle_de_bain_privee: "Salle de bain privée", douche: "Douche", baignoire: "Baignoire", eau_chaude: "Eau chaude",
  balcon: "Balcon", vue_mer: "Vue sur mer", bureau: "Bureau", moustiquaire: "Moustiquaire", telephone: "Téléphone",
  seche_cheveux: "Sèche-cheveux", fer_repasser: "Fer à repasser", petit_dejeuner: "Petit-déjeuner inclus",
  service_chambre: "Service en chambre", salon: "Salon", kitchenette: "Kitchenette",
};
