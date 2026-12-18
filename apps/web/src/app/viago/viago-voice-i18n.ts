// Phrases de la voix Viago par langue. La voix suit la langue du telephone ; une langue sans table
// (ou sans voix installee) retombe sur le francais. Les noms de rues ne sont jamais traduits.
// Les traductions n'ont pas ete relues par des locuteurs natifs : a faire relire avant diffusion large.
export type VoiceLang = "fr" | "en" | "es" | "pt" | "de" | "it" | "ar" | "zh" | "nl";
export const VOICE_LANGS: readonly VoiceLang[] = ["fr", "en", "es", "pt", "de", "it", "ar", "zh", "nl"];
export type Side = "left" | "right";

export interface Phrases {
  go: string;
  voiceOn: string;
  recalculating: string;
  recalculated: string;
  fasterRoute: string;
  newRoute: string;
  safetyCar: string;
  safetyMoto: string;
  meters(n: number): string;
  km(m: number): string;
  inDistance(m: number): string;
  alertWhen(m: number): string;
  act: { arrive: string; uturn: string; left: string; right: string; straight: string; roundabout(exit: number | null): string };
  then(action: string): string;
  toward(street: string): string;
  sideShort(side: Side): string;
  sideFull(side: Side): string;
  keepGoingArrive(dist: string): string;
  keepGoing(dist: string): string;
  destinationIn(dist: string, side: string): string;
  inAbout(dist: string, action: string, where: string, then: string): string;
  aboutMeters(chained: boolean, dist: string, action: string, where: string, then: string): string;
  arrivedSide(side: string): string;
  arrived: string;
  startArrive: string;
  startLine(dist: string, action: string, street: string | null): string;
  alertAhead(name: string, when: string): string;
  alerts: Record<string, string>;
}

const lc = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);
const dec = (n: number, sep: string) => String(n).replace(".", sep);
const hund = (m: number) => Math.round(m / 10) * 10;

type Units = {
  sep: string; few: string; inP: string; justAhead: string;
  /** Francais : singulier jusqu'a 1,9 km. Les autres langues : pluriel des qu'on depasse 1 km. */
  frenchPlural?: boolean;
  /** Place la distance dans « dans X » (par defaut « <inP> X ») ; le chinois met « 后 » apres. */
  inFmt?: (x: string) => string;
  m: (n: number) => string;
  km: (k: number, txt: string, plural: boolean) => string;
};
function distances(u: Units) {
  const inDistance = (m: number): string => {
    const wrap = (x: string) => (u.inFmt ? u.inFmt(x) : `${u.inP} ${x}`);
    if (m < 40) return u.few;
    if (m < 1000) return wrap(u.m(hund(m)));
    const k = Math.round(m / 100) / 10;
    return wrap(u.km(k, dec(k, u.sep), u.frenchPlural ? k >= 2 : k > 1));
  };
  return {
    meters: (n: number) => u.m(n),
    km: (m: number) => { const k = Math.max(1, Math.round(m / 500)) / 2; return u.km(k, dec(k, u.sep), k > 1); },
    inDistance,
    alertWhen: (m: number) => (m < 60 ? u.justAhead : lc(inDistance(m))),
  };
}

const fr: Phrases = {
  go: "Allons-y !", voiceOn: "Guidage vocal activé.", recalculating: "Recalcul de l'itinéraire.", recalculated: "Itinéraire recalculé.",
  fasterRoute: "Un itinéraire plus rapide est disponible.", newRoute: "Nouvel itinéraire.",
  safetyCar: "Ne touchez pas au téléphone en conduisant.",
  safetyMoto: "À moto, gardez les yeux sur la route et ne touchez pas au téléphone en roulant.",
  ...distances({ sep: ",", few: "Dans quelques mètres", inP: "Dans", justAhead: "juste devant", frenchPlural: true,
    m: (n) => `${n} mètres`, km: (_k, t, p) => `${t} ${p ? "kilomètres" : "kilomètre"}` }),
  act: { arrive: "vous arrivez à destination", uturn: "faites demi-tour", left: "tournez à gauche", right: "tournez à droite", straight: "continuez tout droit",
    roundabout: (e) => `au rond-point${e ? `, prenez la ${["", "première", "deuxième", "troisième", "quatrième", "cinquième", "sixième", "septième", "huitième"][e] ?? ""} sortie` : ""}` },
  then: (a) => `, puis ${a}`, toward: (s) => `, vers ${s}`,
  sideShort: (s) => (s === "left" ? "sur votre gauche" : "sur votre droite"),
  sideFull: (s) => (s === "left" ? "votre destination est à gauche" : "votre destination est à droite"),
  keepGoingArrive: (d) => `Continuez tout droit, vous arriverez dans environ ${d}.`,
  keepGoing: (d) => `Continuez tout droit pendant environ ${d}.`,
  destinationIn: (d, s) => `Vous arriverez dans environ ${d}${s ? `, ${s}` : ""}.`,
  inAbout: (d, a, w, t) => `Dans environ ${d}, ${a}${w}${t}.`,
  aboutMeters: (c, d, a, w, t) => `${c ? "Ensuite, dans" : "Dans"} environ ${d}, ${a}${w}${t}.`,
  arrivedSide: (s) => `Vous êtes arrivé, ${s}.`, arrived: "Vous êtes arrivé à destination.",
  startArrive: "Vous arriverez directement à destination.",
  startLine: (d, a, s) => `${d}, ${a}${s ? ` sur ${s}` : ""}.`,
  alertAhead: (n, w) => `Attention, ${n} ${w}.`,
  alerts: { police: "contrôle de police", accident: "accident", traffic: "embouteillage", pothole: "nid-de-poule", flood: "route inondée",
    blocked: "route coupée", bad_track: "piste impraticable", local_access: "accès local bloqué", unpaved: "route non goudronnée",
    no_car: "passage inaccessible en voiture", bridge: "pont ou passage endommagé", hazard: "danger sur la route" },
};

const en: Phrases = {
  go: "Let's go!", voiceOn: "Voice guidance on.", recalculating: "Recalculating the route.", recalculated: "Route recalculated.",
  fasterRoute: "A faster route is available.", newRoute: "New route.",
  safetyCar: "Do not use your phone while driving.",
  safetyMoto: "On a motorcycle, keep your eyes on the road and do not touch your phone while riding.",
  ...distances({ sep: ".", few: "In a few meters", inP: "In", justAhead: "just ahead",
    m: (n) => `${n} meters`, km: (_k, t, p) => `${t} ${p ? "kilometers" : "kilometer"}` }),
  act: { arrive: "you are arriving at your destination", uturn: "make a U-turn", left: "turn left", right: "turn right", straight: "continue straight",
    roundabout: (e) => `at the roundabout${e ? `, take the ${["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"][e] ?? ""} exit` : ""}` },
  then: (a) => `, then ${a}`, toward: (s) => `, toward ${s}`,
  sideShort: (s) => (s === "left" ? "on your left" : "on your right"),
  sideFull: (s) => (s === "left" ? "your destination is on the left" : "your destination is on the right"),
  keepGoingArrive: (d) => `Continue straight, you will arrive in about ${d}.`,
  keepGoing: (d) => `Continue straight for about ${d}.`,
  destinationIn: (d, s) => `You will arrive in about ${d}${s ? `, ${s}` : ""}.`,
  inAbout: (d, a, w, t) => `In about ${d}, ${a}${w}${t}.`,
  aboutMeters: (c, d, a, w, t) => `${c ? "Then, in" : "In"} about ${d}, ${a}${w}${t}.`,
  arrivedSide: (s) => `You have arrived, ${s}.`, arrived: "You have arrived at your destination.",
  startArrive: "You will arrive directly at your destination.",
  startLine: (d, a, s) => `${d}, ${a}${s ? ` onto ${s}` : ""}.`,
  alertAhead: (n, w) => `Warning, ${n} ${w}.`,
  alerts: { police: "police checkpoint", accident: "accident", traffic: "traffic jam", pothole: "pothole", flood: "flooded road",
    blocked: "road closed", bad_track: "impassable track", local_access: "blocked local access", unpaved: "unpaved road",
    no_car: "road not accessible by car", bridge: "damaged bridge or crossing", hazard: "danger on the road" },
};

const es: Phrases = {
  go: "¡Vamos!", voiceOn: "Guía por voz activada.", recalculating: "Recalculando la ruta.", recalculated: "Ruta recalculada.",
  fasterRoute: "Hay una ruta más rápida disponible.", newRoute: "Nueva ruta.",
  safetyCar: "No uses el teléfono mientras conduces.",
  safetyMoto: "En moto, mantén la vista en la carretera y no toques el teléfono mientras conduces.",
  ...distances({ sep: ",", few: "En unos metros", inP: "En", justAhead: "justo delante",
    m: (n) => `${n} metros`, km: (_k, t, p) => `${t} ${p ? "kilómetros" : "kilómetro"}` }),
  act: { arrive: "llegas a tu destino", uturn: "da la vuelta", left: "gira a la izquierda", right: "gira a la derecha", straight: "continúa recto",
    roundabout: (e) => `en la rotonda${e ? `, toma la ${["", "primera", "segunda", "tercera", "cuarta", "quinta", "sexta", "séptima", "octava"][e] ?? ""} salida` : ""}` },
  then: (a) => `, luego ${a}`, toward: (s) => `, hacia ${s}`,
  sideShort: (s) => (s === "left" ? "a tu izquierda" : "a tu derecha"),
  sideFull: (s) => (s === "left" ? "tu destino está a la izquierda" : "tu destino está a la derecha"),
  keepGoingArrive: (d) => `Continúa recto, destino en unos ${d}.`,
  keepGoing: (d) => `Continúa recto durante unos ${d}.`,
  destinationIn: (d, s) => `Llegarás en unos ${d}${s ? `, ${s}` : ""}.`,
  inAbout: (d, a, w, t) => `En unos ${d}, ${a}${w}${t}.`,
  aboutMeters: (c, d, a, w, t) => `${c ? "Después, en" : "En"} unos ${d}, ${a}${w}${t}.`,
  arrivedSide: (s) => `Has llegado, ${s}.`, arrived: "Has llegado a tu destino.",
  startArrive: "Llegarás directamente a tu destino.",
  startLine: (d, a, s) => `${d}, ${a}${s ? ` por ${s}` : ""}.`,
  alertAhead: (n, w) => `Atención, ${n} ${w}.`,
  alerts: { police: "control policial", accident: "accidente", traffic: "atasco", pothole: "bache", flood: "carretera inundada",
    blocked: "carretera cortada", bad_track: "pista intransitable", local_access: "acceso local bloqueado", unpaved: "carretera sin asfaltar",
    no_car: "paso no accesible en coche", bridge: "puente o paso dañado", hazard: "peligro en la carretera" },
};

const pt: Phrases = {
  go: "Vamos!", voiceOn: "Orientação por voz ativada.", recalculating: "Recalculando o trajeto.", recalculated: "Trajeto recalculado.",
  fasterRoute: "Há um trajeto mais rápido disponível.", newRoute: "Novo trajeto.",
  safetyCar: "Não use o telefone ao conduzir.",
  safetyMoto: "De moto, mantenha os olhos na estrada e não mexa no telefone enquanto conduz.",
  ...distances({ sep: ",", few: "Dentro de poucos metros", inP: "Dentro de", justAhead: "logo à frente",
    m: (n) => `${n} metros`, km: (_k, t, p) => `${t} ${p ? "quilómetros" : "quilómetro"}` }),
  act: { arrive: "chega ao seu destino", uturn: "faça inversão de marcha", left: "vire à esquerda", right: "vire à direita", straight: "siga em frente",
    roundabout: (e) => `na rotatória${e ? `, pegue a ${["", "primeira", "segunda", "terceira", "quarta", "quinta", "sexta", "sétima", "oitava"][e] ?? ""} saída` : ""}` },
  then: (a) => `, depois ${a}`, toward: (s) => `, em direção a ${s}`,
  sideShort: (s) => (s === "left" ? "à sua esquerda" : "à sua direita"),
  sideFull: (s) => (s === "left" ? "o seu destino fica à esquerda" : "o seu destino fica à direita"),
  keepGoingArrive: (d) => `Siga em frente, destino dentro de cerca de ${d}.`,
  keepGoing: (d) => `Siga em frente por cerca de ${d}.`,
  destinationIn: (d, s) => `Chegará dentro de cerca de ${d}${s ? `, ${s}` : ""}.`,
  inAbout: (d, a, w, t) => `Dentro de cerca de ${d}, ${a}${w}${t}.`,
  aboutMeters: (c, d, a, w, t) => `${c ? "Depois, dentro de" : "Dentro de"} cerca de ${d}, ${a}${w}${t}.`,
  arrivedSide: (s) => `Chegou, ${s}.`, arrived: "Chegou ao seu destino.",
  startArrive: "Chegará diretamente ao seu destino.",
  startLine: (d, a, s) => `${d}, ${a}${s ? ` em ${s}` : ""}.`,
  alertAhead: (n, w) => `Atenção, ${n} ${w}.`,
  alerts: { police: "controlo policial", accident: "acidente", traffic: "engarrafamento", pothole: "buraco na estrada", flood: "estrada inundada",
    blocked: "estrada cortada", bad_track: "caminho intransitável", local_access: "acesso local bloqueado", unpaved: "estrada sem pavimento",
    no_car: "passagem inacessível de carro", bridge: "ponte ou passagem danificada", hazard: "perigo na estrada" },
};

const de: Phrases = {
  go: "Los geht's!", voiceOn: "Sprachführung aktiviert.", recalculating: "Route wird neu berechnet.", recalculated: "Route neu berechnet.",
  fasterRoute: "Eine schnellere Route ist verfügbar.", newRoute: "Neue Route.",
  safetyCar: "Benutzen Sie das Handy nicht während der Fahrt.",
  safetyMoto: "Halten Sie auf dem Motorrad den Blick auf der Straße und berühren Sie das Handy während der Fahrt nicht.",
  ...distances({ sep: ",", few: "In wenigen Metern", inP: "In", justAhead: "direkt voraus",
    m: (n) => `${n} Metern`, km: (k, t) => (k === 1 ? "einem Kilometer" : `${t} Kilometern`) }),
  act: { arrive: "Sie erreichen Ihr Ziel", uturn: "wenden", left: "links abbiegen", right: "rechts abbiegen", straight: "geradeaus weiterfahren",
    roundabout: (e) => `im Kreisverkehr${e ? `, die ${["", "erste", "zweite", "dritte", "vierte", "fünfte", "sechste", "siebte", "achte"][e] ?? ""} Ausfahrt nehmen` : ""}` },
  then: (a) => `, dann ${a}`, toward: (s) => `, Richtung ${s}`,
  sideShort: (s) => (s === "left" ? "auf der linken Seite" : "auf der rechten Seite"),
  sideFull: (s) => (s === "left" ? "Ihr Ziel liegt links" : "Ihr Ziel liegt rechts"),
  keepGoingArrive: (d) => `Geradeaus weiter, Ziel in etwa ${d}.`,
  keepGoing: (d) => `Geradeaus weiter, nächste Anweisung in etwa ${d}.`,
  destinationIn: (d, s) => `Sie erreichen Ihr Ziel in etwa ${d}${s ? `, ${s}` : ""}.`,
  inAbout: (d, a, w, t) => `In etwa ${d} ${a}${w}${t}.`,
  aboutMeters: (c, d, a, w, t) => `${c ? "Danach in" : "In"} etwa ${d} ${a}${w}${t}.`,
  arrivedSide: (s) => `Sie haben Ihr Ziel erreicht, ${s}.`, arrived: "Sie haben Ihr Ziel erreicht.",
  startArrive: "Sie erreichen Ihr Ziel direkt.",
  startLine: (d, a, s) => `${d} ${a}${s ? ` auf ${s}` : ""}.`,
  alertAhead: (n, w) => `Achtung, ${n} ${w}.`,
  alerts: { police: "Polizeikontrolle", accident: "Unfall", traffic: "Stau", pothole: "Schlagloch", flood: "überflutete Straße",
    blocked: "gesperrte Straße", bad_track: "unpassierbare Piste", local_access: "gesperrter lokaler Zugang", unpaved: "unbefestigte Straße",
    no_car: "für Autos unpassierbare Stelle", bridge: "beschädigte Brücke oder Passage", hazard: "Gefahr auf der Straße" },
};

const it: Phrases = {
  go: "Andiamo!", voiceOn: "Guida vocale attivata.", recalculating: "Ricalcolo del percorso.", recalculated: "Percorso ricalcolato.",
  fasterRoute: "È disponibile un percorso più veloce.", newRoute: "Nuovo percorso.",
  safetyCar: "Non usare il telefono mentre guidi.",
  safetyMoto: "In moto, tieni gli occhi sulla strada e non toccare il telefono mentre guidi.",
  ...distances({ sep: ",", few: "Tra pochi metri", inP: "Tra", justAhead: "subito davanti",
    m: (n) => `${n} metri`, km: (_k, t, p) => `${t} ${p ? "chilometri" : "chilometro"}` }),
  act: { arrive: "arrivi a destinazione", uturn: "fai inversione a U", left: "svolta a sinistra", right: "svolta a destra", straight: "continua dritto",
    roundabout: (e) => `alla rotatoria${e ? `, prendi la ${["", "prima", "seconda", "terza", "quarta", "quinta", "sesta", "settima", "ottava"][e] ?? ""} uscita` : ""}` },
  then: (a) => `, poi ${a}`, toward: (s) => `, verso ${s}`,
  sideShort: (s) => (s === "left" ? "alla tua sinistra" : "alla tua destra"),
  sideFull: (s) => (s === "left" ? "la tua destinazione è a sinistra" : "la tua destinazione è a destra"),
  keepGoingArrive: (d) => `Continua dritto, destinazione tra circa ${d}.`,
  keepGoing: (d) => `Continua dritto per circa ${d}.`,
  destinationIn: (d, s) => `Arriverai a destinazione tra circa ${d}${s ? `, ${s}` : ""}.`,
  inAbout: (d, a, w, t) => `Tra circa ${d}, ${a}${w}${t}.`,
  aboutMeters: (c, d, a, w, t) => `${c ? "Poi, tra" : "Tra"} circa ${d}, ${a}${w}${t}.`,
  arrivedSide: (s) => `Sei arrivato, ${s}.`, arrived: "Sei arrivato a destinazione.",
  startArrive: "Arriverai direttamente a destinazione.",
  startLine: (d, a, s) => `${d}, ${a}${s ? ` su ${s}` : ""}.`,
  alertAhead: (n, w) => `Attenzione, ${n} ${w}.`,
  alerts: { police: "posto di blocco della polizia", accident: "incidente", traffic: "traffico intenso", pothole: "buca", flood: "strada allagata",
    blocked: "strada chiusa", bad_track: "pista impraticabile", local_access: "accesso locale bloccato", unpaved: "strada non asfaltata",
    no_car: "passaggio non accessibile in auto", bridge: "ponte o passaggio danneggiato", hazard: "pericolo sulla strada" },
};

const ar: Phrases = {
  go: "هيا بنا!", voiceOn: "تم تفعيل الإرشاد الصوتي.", recalculating: "جارٍ إعادة حساب المسار.", recalculated: "تمت إعادة حساب المسار.",
  fasterRoute: "يتوفر مسار أسرع.", newRoute: "مسار جديد.",
  safetyCar: "لا تستخدم هاتفك أثناء القيادة.",
  safetyMoto: "على الدراجة النارية، أبقِ عينيك على الطريق ولا تلمس هاتفك أثناء القيادة.",
  ...distances({ sep: ".", few: "بعد أمتار قليلة", inP: "بعد", justAhead: "أمامك مباشرة",
    m: (n) => `${n} متر`, km: (_k, t) => `${t} كيلومتر` }),
  act: { arrive: "ستصل إلى وجهتك", uturn: "قم بالدوران للخلف", left: "انعطف يسارًا", right: "انعطف يمينًا", straight: "تابع بشكل مستقيم",
    roundabout: (e) => `عند الدوار${e ? `، خذ المخرج ${["", "الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن"][e] ?? ""}` : ""}` },
  then: (a) => `، ثم ${a}`, toward: (s) => `، باتجاه ${s}`,
  sideShort: (s) => (s === "left" ? "على يسارك" : "على يمينك"),
  sideFull: (s) => (s === "left" ? "وجهتك على اليسار" : "وجهتك على اليمين"),
  keepGoingArrive: (d) => `تابع بشكل مستقيم، وجهتك بعد حوالي ${d}.`,
  keepGoing: (d) => `تابع بشكل مستقيم لمسافة حوالي ${d}.`,
  destinationIn: (d, s) => `ستصل إلى وجهتك بعد حوالي ${d}${s ? `، ${s}` : ""}.`,
  inAbout: (d, a, w, t) => `بعد حوالي ${d}، ${a}${w}${t}.`,
  aboutMeters: (c, d, a, w, t) => `${c ? "ثم بعد" : "بعد"} حوالي ${d}، ${a}${w}${t}.`,
  arrivedSide: (s) => `لقد وصلت، ${s}.`, arrived: "لقد وصلت إلى وجهتك.",
  startArrive: "ستصل مباشرة إلى وجهتك.",
  startLine: (d, a, s) => `${d}، ${a}${s ? ` في ${s}` : ""}.`,
  alertAhead: (n, w) => `تنبيه، ${n} ${w}.`,
  alerts: { police: "حاجز شرطة", accident: "حادث", traffic: "ازدحام مروري", pothole: "حفرة في الطريق", flood: "طريق غمرته المياه",
    blocked: "طريق مقطوع", bad_track: "مسار غير صالح للسير", local_access: "مدخل محلي مغلق", unpaved: "طريق غير معبّد",
    no_car: "ممر لا تمر منه السيارات", bridge: "جسر أو ممر متضرر", hazard: "خطر على الطريق" },
};

const zh: Phrases = {
  go: "出发！", voiceOn: "语音导航已开启。", recalculating: "正在重新规划路线。", recalculated: "路线已重新规划。",
  fasterRoute: "有更快的路线可用。", newRoute: "新路线。",
  safetyCar: "驾驶时请勿使用手机。",
  safetyMoto: "骑摩托车时请目视前方，行驶中不要触碰手机。",
  ...distances({ sep: ".", few: "几米后", inP: "", inFmt: (x) => `${x}后`, justAhead: "就在前方",
    m: (n) => `${n}米`, km: (_k, t) => `${t}公里` }),
  act: { arrive: "您即将到达目的地", uturn: "请掉头", left: "请左转", right: "请右转", straight: "请直行",
    roundabout: (e) => `在环岛处${e ? `，从第${["", "一", "二", "三", "四", "五", "六", "七", "八"][e] ?? ""}个出口驶出` : ""}` },
  then: (a) => `，然后${a}`, toward: (s) => `，前往${s}`,
  sideShort: (s) => (s === "left" ? "在您的左侧" : "在您的右侧"),
  sideFull: (s) => (s === "left" ? "目的地在左侧" : "目的地在右侧"),
  keepGoingArrive: (d) => `请直行，目的地在前方大约${d}。`,
  keepGoing: (d) => `请直行约${d}。`,
  destinationIn: (d, s) => `您将在大约${d}后到达目的地${s ? `，${s}` : ""}。`,
  inAbout: (d, a, w, t) => `大约${d}后，${a}${w}${t}。`,
  aboutMeters: (c, d, a, w, t) => `${c ? "接着，" : ""}大约${d}后，${a}${w}${t}。`,
  arrivedSide: (s) => `您已到达，${s}。`, arrived: "您已到达目的地。",
  startArrive: "您将直接到达目的地。",
  startLine: (d, a, s) => `${d}，${a}${s ? `，进入${s}` : ""}。`,
  alertAhead: (n, w) => `注意，${w}有${n}。`,
  alerts: { police: "警察检查", accident: "交通事故", traffic: "交通拥堵", pothole: "坑洼", flood: "道路被淹",
    blocked: "道路中断", bad_track: "无法通行的便道", local_access: "本地通道被封", unpaved: "未铺装道路",
    no_car: "汽车无法通过的路段", bridge: "桥梁或通道受损", hazard: "道路危险" },
};

const nl: Phrases = {
  go: "Daar gaan we!", voiceOn: "Spraakbegeleiding aan.", recalculating: "Route wordt opnieuw berekend.", recalculated: "Route opnieuw berekend.",
  fasterRoute: "Er is een snellere route beschikbaar.", newRoute: "Nieuwe route.",
  safetyCar: "Gebruik uw telefoon niet tijdens het rijden.",
  safetyMoto: "Houd op de motor uw ogen op de weg en raak uw telefoon niet aan tijdens het rijden.",
  ...distances({ sep: ",", few: "Over enkele meters", inP: "Over", justAhead: "direct voor u",
    m: (n) => `${n} meter`, km: (_k, t) => `${t} kilometer` }),
  act: { arrive: "u bent bijna op uw bestemming", uturn: "keer om", left: "ga linksaf", right: "ga rechtsaf", straight: "ga rechtdoor",
    roundabout: (e) => `op de rotonde${e ? `, neem de ${["", "eerste", "tweede", "derde", "vierde", "vijfde", "zesde", "zevende", "achtste"][e] ?? ""} afslag` : ""}` },
  then: (a) => `, daarna ${a}`, toward: (s) => `, richting ${s}`,
  sideShort: (s) => (s === "left" ? "aan uw linkerkant" : "aan uw rechterkant"),
  sideFull: (s) => (s === "left" ? "uw bestemming ligt links" : "uw bestemming ligt rechts"),
  keepGoingArrive: (d) => `Ga rechtdoor, bestemming over ongeveer ${d}.`,
  keepGoing: (d) => `Ga rechtdoor, ongeveer ${d}.`,
  destinationIn: (d, s) => `U bent over ongeveer ${d} op uw bestemming${s ? `, ${s}` : ""}.`,
  inAbout: (d, a, w, t) => `Over ongeveer ${d}, ${a}${w}${t}.`,
  aboutMeters: (c, d, a, w, t) => `${c ? "Daarna, over" : "Over"} ongeveer ${d}, ${a}${w}${t}.`,
  arrivedSide: (s) => `U bent aangekomen, ${s}.`, arrived: "U bent aangekomen op uw bestemming.",
  startArrive: "U komt direct aan op uw bestemming.",
  startLine: (d, a, s) => `${d}, ${a}${s ? ` op ${s}` : ""}.`,
  alertAhead: (n, w) => `Let op, ${n} ${w}.`,
  alerts: { police: "politiecontrole", accident: "ongeluk", traffic: "file", pothole: "kuil in de weg", flood: "overstroomde weg",
    blocked: "afgesloten weg", bad_track: "onbegaanbaar pad", local_access: "geblokkeerde lokale toegang", unpaved: "onverharde weg",
    no_car: "doorgang niet toegankelijk voor auto's", bridge: "beschadigde brug of doorgang", hazard: "gevaar op de weg" },
};

const BOOK: Record<VoiceLang, Phrases> = { fr, en, es, pt, de, it, ar, zh, nl };
export function phrases(lang: VoiceLang): Phrases { return BOOK[lang] ?? fr; }
