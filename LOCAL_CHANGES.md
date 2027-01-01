# Lokālie labojumi — 2026-10-18

- Papildinājuma mape, Python ieejas fails un manifests pārdēvēti par `1stNesting`; versija ir `0.01`. UUID saglabāts.
- Fusion vecā lokālā saite aizstāta ar jauno mapi. Saglabāta lietotāja ieslēgtā automātiskā palaišana.
- Sākotnējais `32x32.png` bija 181×176 pikseļi. Oriģinālais attēls tagad glabājas `resources/source/`; komandu resursi ir SVG ar precīziem 16×16 un 32×32 izmēriem un saglabātām attēla proporcijām. SVG ietver sākotnējo PNG bez tā pārveidošanas.
- `tools/build_icons.py` reproducē abus ikonu resursus no oriģināla.
- Atjaunināti testu un resursu ģeneratora ceļi. Sesija un ģeometrijas faili pārvietoti kopā ar papildinājumu.

Pārbaudīts: 12 Python kodola testi, 16 pārlūka GUI pārbaudes, reģistrācija un palaišana atvērtajā Fusion, pareizs nosaukums/versija sarakstā, 32×32 rīkjoslas un 16×16 izvēlnes ikonas, paneļa savienojums ar Fusion un saglabātās sesijas ielāde. Izmaiņas veiktas tikai lokāli.

Fusion nosaukumu nosaka mapes un galveno failu nosaukumi: [Autodesk dokumentācija](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/WritingDebugging_UM.htm). Ikonu izmēri un SVG atbalsts: [Autodesk UI dokumentācija](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/UserInterface_UM.htm).

## Komponentu rekursīvā atlase — 2026-10-18

`adapters/fusion_geometry.py` tagad pārmeklē atlasītās komponentes tiešos body un visu tās apakškomponenšu body. Eksemplāri tiek apstaigāti ar `Occurrence.childOccurrences`, saglabājot montāžas kontekstu. Atbalstīta arī `Component` atlase. Pārklājošās atlasēs vienu body pievieno vienreiz, bet dažādos komponentes eksemplāros esošos body saglabā atsevišķi. Viena nederīga body kļūda neaptur pārējo body pievienošanu. Tukšai komponentei tiek parādīts paskaidrojums.

Pārbaudīts: 7 atlases regresijas testi (`tests/test_selection.py`), tostarp vairākos līmeņos ligzdota struktūra, atsevišķi eksemplāri, pārklājoša atlase, tukša komponente un nederīgs body; atkārtoti iziet visi 12 kodola testi. Atvērtajā skapja projektā atlasīta vecākā `Jumts:1` komponente; ar “Pievienot izvēlētās” veiksmīgi pievienots apakškomponentes body `Jumts`, biezums 16 mm. Papildinājums pārielādēts Fusion.

Montāžas konteksts: [Autodesk Occurrence.childOccurrences](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_Occurrence_childOccurrences.htm).

## Visu rindu atlases pārslēgšana — 2026-10-18

Detaļu tabulas poga pārdēvēta par “Izvēlēties/noņemt visu” (angliski “Select/deselect all”). Ja nav atzīmēta neviena rinda, poga atzīmē visas. Ja ir atzīmēta kaut viena rinda, poga noņem visus atzīmējumus. Atjaunināts arī tulkojumu ģenerators. Visas 20 GUI pārbaudes iziet, tostarp jaunās pārbaudes pogas tekstam un pārejām neviena → visas, visas → neviena, viena → neviena.

## Visas valodas un jauna sesija — 2026-10-23

Tulkojumu avots: [FreeCAD 1st-Nesting, 0b80b76fdb276296ab7ffe4f30f9ef0bbd524d62](https://github.com/ingussp/1st-Nesting/tree/0b80b76fdb276296ab7ffe4f30f9ef0bbd524d62/lng), FreeCAD darba vides versija 1.04. Pārnesti visi 50 avota katalogi (ieskaitot angļu valodu). `tools/build_translations.py` piesaista Fusion laukus, cilnes, pogas un dialogus esošajām FreeCAD atslēgām visās valodās; agrākie tikai en/lv papildu katalogi aizstāti. Dažiem laukiem izmantoti īsāki avota virsraksti vai apvienoti esošie tulkojumi. Preču nosaukumi un tehniskie apzīmējumi saglabāti. Atjaunināti arī pieejamības nosaukumi, native komandu nosaukumi, importēšanas/saglabāšanas dialogu virsraksti, paziņojumi un SVG atskaites. Detalizētās tehniskās kļūdas paliek diagnostikas žurnālos; lietotāja paziņojumi izmanto katalogus.

Atkārtoti atverot paslēptu paneli, tiek izveidota jauna sesija un jauns pārlūka panelis. Iepriekšējais aprēķins tiek apturēts; detaļu un materiālu saraksti, rezultāts, atlase un aprēķina statuss sākas no jauna. Iestatījumi atgriežas noklusētajās vērtībās, saglabājot tikai valodas izvēli. Iepriekšējo sesiju dati no diska vairs netiek atjaunoti. Novēlotus vecā paneļa pieprasījumus noraida sesijas identifikators. Iestatījumu atvēršana jau redzamā panelī pašreizējo darbu neizdzēš.

Pārbaudes: visas 50 valodas, 129 tekstu atslēgas, četras cilnes un astoņi dialogi katrā valodā; nav trūkstošu atslēgu vai pāriešanas uz angļu rezerves tekstu (`tests/LOCALIZATION_RESULTS.json`). Pieci sesiju dzīvescikla testi, 12 kodola testi, septiņi komponentu atlases testi un 20 GUI pārbaudes. Fusion vidē pārbaudīta vācu valodas izvēle, testa materiāla pievienošana un paneļa aizvēršana/atvēršana: materiālu skaits atgriežas no 1 uz 0, valoda saglabājas, atveras pirmā cilne ar tukšiem sarakstiem. Visi labojumi veikti lokāli.

## DXF atgriezumu redaktors un atlase pirms atvēršanas — 2026-10-23

- Taisnstūra loksnes laukiem visās 50 valodās pievienoti asu apzīmējumi: platums (X), augstums (Y).
- DXF atgriezumus tagad nolasa tieši materiālu sarakstā; Fusion dokumentu un skiču importu šai darbībai neizmanto. `services/dxf_stock.py` pārveido mērvienības uz mm, savieno arī apgrieztus/nepareizā secībā esošus nogriežņus, aproksimē lokus/apļus/elipses un polyline bulge segmentus un pārbauda noslēgtās kontūras. Neskaidru topoloģiju un neatbalstītas ģeometrijas noraida.
- Materiāla rindas atlase rāda priekšskatījumu. “Rediģēt” vai dubultklikšķis atver atgriezuma dialogu: caurumus var pārslēgt ar klikšķi kontūrā, ķeksīti vai tastatūru; tekstūrai var izvēlēties X/Y/—. Parādās četru garāko īsto ārmalu izmēri un tekstūras bulta. Ir pietuvināšana, pārvilkšana un skata ietilpināšana. Atcelt izmet melnrakstu; Saglabāt saglabā kontūru un izvēles, nepārvēršot atgriezumu taisnstūrī.
- Jaunie atgriezumi sākas bez atzīmētiem caurumiem, tāpat kā FreeCAD. Tikai atzīmētās iekšējās kontūras nodod nesting dzinējam kā aizliegtās zonas; Y tekstūrai tās pagriež kopā ar ārējo kontūru. Veciem materiālu datiem bez `selectedHoles` saglabāta iepriekšējā visu caurumu interpretācija.
- Atverot aizvērtu paneli, pašreizējā Fusion koka atlase automātiski nonāk jaunās sesijas detaļu sarakstā. Atlasi uztver komandas izveides laikā, pirms Fusion to var notīrīt komandas izpildē. Izmanto to pašu rekursīvo komponentu apstaigāšanu un eksemplāru deduplikāciju. Jau atvērta paneļa komandas un atkārtoti HTML savienojuma pieprasījumi detaļas nepievieno atkārtoti.

Pārbaudīts lokālajā Fusion ar atvērto skapi: atlasot `Jumts:1` un atverot paneli, automātiski pievienojas `Jumts` body (16 mm). Lietotāja DXF atgriezums importējas tikai panelī, izmērs 1704 × 1441 mm, sešas ārmalas un divi apaļi caurumi; jaunā Fusion cilne netiek izveidota. Pārbaudīta cauruma izvēle gan kontūrā, gan sarakstā, Y tekstūras bulta un abu caurumu saglabāšana. Reālais aprēķins izvieto Jumts detaļu, neskarot abus atzīmētos caurumus; pārbaudītas arī iegūtās koordinātas.

Automātiskās pārbaudes: 38 Python testi, tostarp reāls CLI aprēķins ar caurumu šķērsošanas pārbaudēm; pamata GUI testi un atsevišķs lokšņu redaktora scenārijs (arī lietotāja DXF kontūru); visas 50 valodas, 136 teksta atslēgas, četras cilnes un deviņi dialogi. Lietotāja DXF un darba sesijas paliek ignorētajos lokālajos datos.

## Detaļu priekšskatījums un apakšējās atlases pogas

- Ja detaļu tabulā ir vairāk nekā piecas rindas, zem tabulas atkārto “Izvēlēties/noņemt visu” un “Noņemt izvēlētās”. Izmanto tās pašas darbības un tulkojumus kā augšējās pogas; pie piecām vai mazāk rindām apakšējo rīkjoslu nerāda.
- Pievienojot detaļas, automātiski izveidojas atsevišķs `1stNesting_Preview` Fusion dokuments. Priekšskatījumā ir oriģinālo BRep kopijas ar urbumiem/frēzējumiem, daudzuma eksemplāri, kvadrātveida perimetri un FreeCAD katalogu virsraksti “Parts without texture direction” / “Parts with texture direction” visās 50 valodās.
- Izmantota FreeCAD rindās kārtošanas pieeja ar laukuma noteiktu sākotnējo platumu; Fusion variantā rāmjus paplašina līdz saturs tiešām ietilpst kvadrātā. Tas ir ātrs sagatavošanas priekšskatījums. Produkcijas nesting aprēķins paliek atsevišķs.
- Atlasītas divas lielākās plaknes. Priekšroka ir virsmai ar vairāk iekšējām kontūrām, pēc tam mazākam neto laukumam, kas palīdz arī malu frēzējumiem. Izvēlēto ārējo normāli pavērš uz +Z. Skapja sarežģītajiem sānu paneļiem nepieciešamības gadījumā izmanto Fusion `createProjectedBodyOutline`; detaļu neaizstāj ar tās gabarītu taisnstūri.
- X/Y, iespējotā individuālā leņķa, daudzuma, rotāciju un dzēšanas izmaiņas atjauno priekšskatījumu. Tekstūras detaļas nonāk zemāk zilajā kvadrātā, Y un individuālo leņķi normalizējot tāpat kā nesting ievadē. Pārējās ir augšējā sarkanajā kvadrātā. Virsrakstiem ir kopīgs salasāms izmērs; kamera ietver arī rāmjus un uzrakstus.
- Priekšskatījuma dokuments tiek izmantots atkārtoti, aizvietojot tikai papildinājuma ģenerēto saturu. Neizmainīts saglabāšanas pieprasījums kopijas nepārveido. Tukša jauna sesija notīra vecās kopijas; manuāli aizvērts priekšskatījums tiek izveidots no jauna. Avota modeļi netiek mainīti.
- Atspējotam individuālajam leņķim saglabātā agrākā vērtība vairs neietekmē nesting ievadi; priekšskatījuma un dzinēja leņķi sakrīt.

Pārbaudes: Python modeļa, atlases, sesiju un dzinēja testi, pamata GUI, DXF loksnes redaktors un atsevišķs 5/6 rindu robežgadījuma scenārijs; visu 50 valodu pārbaude. `tests/FusionPreviewTest/` pārbauda divus aklos urbumus augšā un vienu apakšā, vertikālu paneli, precīza tilpuma saglabāšanu, grupu rāmjus, teksta/daudzuma izmaiņas, priekšskatījuma dokumenta atkārtotu izmantošanu un aizvēršanu/atjaunošanu. Vietējā Fusion 2706.1.14 iziet 34 native pārbaudes. Reālajā skapī pievienotas visas 28 atlasītās detaļas, tostarp četri agrāk noraidītie `L sans` / `K Sans` eksemplāri; pārbaudīta Jumts pārvietošana uz X tekstūras grupu un apakšējās atlases pogas.

## Fusion automātiskās startēšanās kļūda (2026-10-25)

Žurnālā apstiprināts: automātiskās ielādes laikā run() atvēra paneli un palette.isVisible izraisīja RuntimeError: InternalValidationError : pArea. Rīkjoslas komandas jau bija izveidotas, tāpēc vēlāk papildinājums darbojās. Automātiskajā IsApplicationStartup režīmā tagad reģistrē tikai komandas; paneli atver lietotāja pieprasījums. Manuāla palaišana joprojām atver paneli un pievieno pašreizējo atlasi.

Pārbaudīti visi 48 Python testi, arī paneļa apgabala nepieejamība startēšanās laikā un manuālās palaišanas atlase. Reālajā Fusion papildinājums apturēts/palaists, pēc tam Fusion pilnībā aizvērts un palaists no jauna ar automātisko ielādi: kļūdas logs neparādījās, abas Nesting komandas bija pieejamas un panelis atvērās no rīkjoslas. addin-errors.log izmērs un pēdējās izmaiņas palika nemainīgas.

## Abpusēja detaļu atlase (2026-10-25)

Tabulas rindas klikšķis un ķeksīši atlasa atbilstošās kopijas Fusion priekšskatījumā. Ctrl klikšķis tabulā pārslēdz papildu rindas. Priekšskatījuma atlase (arī vairākas detaļas) izceļ un ieķeksē atbilstošās rindas; klikšķis tukšumā noņem atlasi. Virsmas, malas, komponentu zari un 2D līknes tiek sasaistītas ar detaļu ID, atribūtus lasot no nativeObject, jo Fusion montāžas konteksta kopijas tos neuzrāda tieši. Tabula atjauno tikai atlases klases un ķeksīšus; native paziņojums netiek sūtīts atpakaļ, un vecas sesijas paziņojumi tiek ignorēti. Atlase nav darba sesijas dati un nerada ģeometrijas pārbūvi; izklājuma pārbūve saglabā vēl esošo rindu atlasi. Sasaisti izmanto tikai papildinājuma priekšskatījumā; oriģinālā modeļa atlase paliek brīva detaļu pievienošanai.

Pārbaudīti Python atlases un sesiju regresiju testi, pilnā GUI pārbaude un atsevišķs selection_sync.cjs scenārijs. Fusion 2706.1.14 iziet 40 native pārbaudes (ieskaitot daudzuma kopijas, virsmas/malas, grupas, 2D līknes, izklājuma pārbūvi). Atvērtajā Fusion papildinājums pārlādēts un ar divām ģenerētām testa detaļām pārbaudīti abi atlases virzieni, vairākatlase laukumā un atlases notīrīšana; abi ķeksīši un izcelšana seko priekšskatījumam.

## Aprēķina poga un precīzs rezultāts Fusion cilnē (2026-10-26)

Run Nesting vairs netiek atspējota tukšai ievadei vai aktīva aprēķina laikā. Klikšķis bez aktīvām detaļām/loksnēm parāda tulkotu kļūdas dialogu; biezumu atšķirībām paliek obligāts apstiprinājuma solis. Atkārtots aprēķins jau strādājoša procesa laikā netiek palaists. Rezultāta poga pārdēvēta par Show result in a separate tab / Rādīt rezultātu atsevišķā cilnē, ar skaidru tekstu visās 50 valodās.

Novērsta 3D nobīde 180° un citām rotācijām: CLI x/y ir nobīde no rotācijas sākumpunkta, bet iepriekšējais kods atkārtoti atņēma pagrieztās kontūras minimumu. Kopīgs domain/placement.py tagad nosaka stingru XY pārveidojumu no publicētās kontūras; to izmanto gan BRep kopijas, gan atskaites caurumi. Rezultātā lieto tikai Z rotāciju, saglabājot iesaldēto sagatavoto augšpusi/apakšpusi. Vairākām loksnēm saglabā 50 mm atstarpi. Y tekstūras loksnes un detaļas normalizē horizontāli; tekstūras detaļu ievadei ir [0,180], un tabula rāda tieši šo ierobežojumu. Rezultāta rotācijas tiek pārbaudītas pret ievades atļautajiem leņķiem.

Pārbaudes: 62 Python testi, pamata GUI, lokšņu redaktors, apakšējās pogas, abpusējā atlase, jauns Run validācijas scenārijs; 50 valodas un 138 statiskās atslēgas. Poļu 2 stāvi saglabātajai 77 detaļu tekstūras ievadei veikts jauns īsts CLI aprēķins: 76 izvietotas, 1 neizvietota, 4 loksnes, rotācijas tikai 0/180. Visu publicēto kontūru pārbaude: nav pārklāšanās, nav detaļu ārpus loksnēm, stingrā pārveidojuma maksimālā kļūda zem 0.000001 mm. Fusion 2706.1.14 iziet 306 native pārbaudes: visiem 76 korpusiem salīdzinātas kontūru robežas, tilpums un augšējo plakņu pazīmes; 19 gabarītu ziņā pārklājošiem pāriem precīzā BRep krustošanās ir tukša. Svaigi pievienojot visu modeli, atlasē ir 79 korpusi, no kuriem Body45 ir 5 mm un viens Body1 ir 3.2 mm; panelis parāda atšķirīgo biezumu brīdinājumu. Run poga bez loksnes Fusion vidē pārbaudīta ar skaidru kļūdas dialogu.
