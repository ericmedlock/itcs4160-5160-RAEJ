-- RAEJ demo seed: schema + the Yopowi dictionary (lang, pos, lexeme, sense),
-- supplement words, derivations and grammar rules. Embeddings and the
-- analytics tables are empty. No owners or grants, so it loads into any
-- Postgres 16 that has the pgvector extension available.
--
-- Load into an EMPTY database (it creates the tables):
--     psql -U <user> -d <db> -f db/raej_demo_seed.sql
-- docker compose loads it automatically the first time the postgres volume
-- is created; ./setup.sh loads it into an existing empty volume.
--
-- Regenerate (after changing the schema, the loaders or data/conlang/),
-- from a fresh EMPTY database so no embeddings or fact_translation rows get in:
--     createdb -U <user> <db>
--     POSTGRES_DB=<db> bash db/load_db.sh --yes
--         (runs python db/init_db.py --yes, then python -m app.ingestion.run_ingestion
--          --lang-code yopowi --lang-name Yopowi --dictionary data/conlang/YopowiDictionary.csv
--          --vulgar data/conlang/Yopowi.vulgar --supplement data/conlang/YopowiSupplement.csv)
--     pg_dump -U <user> -d <db> --no-owner --no-privileges \
--         | grep -v '^\\\(un\)\?restrict ' > db/raej_demo_seed.sql
--     then put this header back on top. Use pg_dump 16 (e.g. docker exec postgres pg_dump ...).

--
-- PostgreSQL database dump
--


-- Dumped from database version 16.15 (Debian 16.15-1.pgdg12+2)
-- Dumped by pg_dump version 16.15 (Debian 16.15-1.pgdg12+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;


--
-- Name: EXTENSION vector; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION vector IS 'vector data type and ivfflat and hnsw access methods';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: derivation; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.derivation (
    derivation_id bigint NOT NULL,
    derived_lexeme_id bigint NOT NULL,
    english_head text NOT NULL,
    recipe text NOT NULL
);


--
-- Name: derivation_derivation_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.derivation ALTER COLUMN derivation_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.derivation_derivation_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: derivation_part; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.derivation_part (
    derivation_id bigint NOT NULL,
    part_order smallint NOT NULL,
    part_kind text NOT NULL,
    base_lexeme_id bigint,
    ref_text text NOT NULL,
    CONSTRAINT derivation_part_check CHECK (((part_kind = 'base'::text) OR (base_lexeme_id IS NULL))),
    CONSTRAINT derivation_part_part_kind_check CHECK ((part_kind = ANY (ARRAY['base'::text, 'affix'::text])))
);


--
-- Name: dim_date; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dim_date (
    date_key integer NOT NULL,
    day date NOT NULL,
    year smallint NOT NULL,
    month smallint NOT NULL,
    iso_week smallint NOT NULL
);


--
-- Name: dim_model; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dim_model (
    model_id smallint NOT NULL,
    provider text NOT NULL,
    model_name text NOT NULL,
    CONSTRAINT dim_model_provider_check CHECK ((provider = ANY (ARRAY['lmstudio'::text, 'ollama'::text, 'openai'::text])))
);


--
-- Name: dim_model_model_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.dim_model ALTER COLUMN model_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.dim_model_model_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: dim_prompt; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dim_prompt (
    prompt_id smallint NOT NULL,
    version text NOT NULL,
    template_hash text NOT NULL
);


--
-- Name: dim_prompt_prompt_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.dim_prompt ALTER COLUMN prompt_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.dim_prompt_prompt_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: fact_translation; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fact_translation (
    translation_id bigint NOT NULL,
    date_key integer NOT NULL,
    lang_id smallint NOT NULL,
    model_id smallint NOT NULL,
    prompt_id smallint NOT NULL,
    direction text NOT NULL,
    retrieval_enabled boolean NOT NULL,
    source_text text NOT NULL,
    output_text text,
    latency_ms integer,
    tokens_in integer,
    tokens_out integer,
    oov_count smallint,
    e2_accuracy real,
    e3_roundtrip real,
    CONSTRAINT fact_translation_direction_check CHECK ((direction = ANY (ARRAY['en_to_target'::text, 'target_to_en'::text])))
);


--
-- Name: fact_translation_translation_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.fact_translation ALTER COLUMN translation_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.fact_translation_translation_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: grammar_rule; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.grammar_rule (
    rule_id bigint NOT NULL,
    lang_id smallint NOT NULL,
    rule_key text NOT NULL,
    kind text NOT NULL,
    concept_tags text[] DEFAULT '{}'::text[] NOT NULL,
    doc jsonb NOT NULL,
    source_hash text NOT NULL,
    CONSTRAINT grammar_rule_kind_check CHECK ((kind = ANY (ARRAY['typology'::text, 'orthography'::text, 'affix'::text, 'particle'::text, 'pronoun_set'::text, 'possessive_set'::text, 'collision'::text])))
);


--
-- Name: grammar_rule_rule_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.grammar_rule ALTER COLUMN rule_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.grammar_rule_rule_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: lang; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.lang (
    lang_id smallint NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    source_meta jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: lang_lang_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.lang ALTER COLUMN lang_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.lang_lang_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: lexeme; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.lexeme (
    lexeme_id bigint NOT NULL,
    lang_id smallint NOT NULL,
    spelling text NOT NULL,
    ipa text NOT NULL,
    pos_code text NOT NULL,
    raw_english text NOT NULL,
    sense_count smallint NOT NULL,
    is_polysemous_hub boolean GENERATED ALWAYS AS ((sense_count >= 10)) STORED,
    is_derived boolean DEFAULT false NOT NULL,
    source text DEFAULT 'vulgar'::text NOT NULL,
    source_row_hash text NOT NULL,
    CONSTRAINT lexeme_sense_count_check CHECK ((sense_count >= 1)),
    CONSTRAINT lexeme_source_check CHECK ((source = ANY (ARRAY['vulgar'::text, 'supplement'::text])))
);


--
-- Name: lexeme_lexeme_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.lexeme ALTER COLUMN lexeme_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.lexeme_lexeme_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: pos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pos (
    pos_code text NOT NULL,
    label text NOT NULL,
    open_class boolean NOT NULL
);


--
-- Name: sense; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sense (
    sense_id bigint NOT NULL,
    lexeme_id bigint NOT NULL,
    sense_order smallint NOT NULL,
    gloss text NOT NULL,
    gloss_norm text NOT NULL,
    qualifier text
);


--
-- Name: sense_embedding; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sense_embedding (
    sense_id bigint NOT NULL,
    model text NOT NULL,
    embed_text text NOT NULL,
    embedding public.vector(768) NOT NULL
);


--
-- Name: sense_sense_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.sense ALTER COLUMN sense_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.sense_sense_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: v_gloss_candidates; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_gloss_candidates AS
 SELECT l.code AS lang_code,
    s.gloss_norm,
    s.qualifier,
    x.lexeme_id,
    x.spelling,
    x.ipa,
    x.pos_code,
    x.sense_count,
    x.is_polysemous_hub,
    s.sense_id,
    x.source
   FROM ((public.sense s
     JOIN public.lexeme x ON ((x.lexeme_id = s.lexeme_id)))
     JOIN public.lang l ON ((l.lang_id = x.lang_id)));


--
-- Data for Name: derivation; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.derivation (derivation_id, derived_lexeme_id, english_head, recipe) FROM stdin;
1	1251	this	this:dem
2	2296	that	that:dem
3	2741	what	what:det
4	724	which	which:det
5	417	clean	clean:adj
6	896	work	work_(be_employed):v
7	331	change	change:v
8	277	use	use:v
9	1321	care	care:v
10	2988	report	report:v
11	1352	need	need_(require):v
12	2686	support	support:v
13	451	plan	plan:n
14	1233	answer	answer:v
15	2297	national	nation-RELATING.TO
16	1999	cultural	culture-RELATING.TO
17	2973	study	study:v-ACT.OF
18	799	fashionable	fashion-HAVING.QUALITY.OF
19	712	civilization	civilized-QUALITY.OF.BEING
20	1455	lawyer	law-DOER
21	489	chef	cook:v-DOER
22	826	author	write-DOER
23	807	friendly	friend-HAVING.QUALITY.OF
24	2945	thought	think-ACT.OF
25	1212	knowledge	know_(a_fact)-PRODUCT.OF
26	657	violence	violent-QUALITY.OF.BEING
27	113	teacher	school-DOER
28	854	young	youth-HAVING.QUALITY.OF
29	690	sickness	sick-QUALITY.OF.BEING
30	687	beauty	beautiful-QUALITY.OF.BEING
31	2384	govern	government-NOUN.TO.VERB
32	2631	believe	belief-NOUN.TO.VERB
33	649	length	long-QUALITY.OF.BEING
34	2894	service	serve-ACT.OF
35	713	power	powerful-QUALITY.OF.BEING
36	2116	lover	love:v-DOER
37	2500	meet	meeting-NOUN.TO.VERB
38	812	urban	city-HAVING.QUALITY.OF
39	797	healthy	health-HAVING.QUALITY.OF
40	2353	hunter	hunt:v-DOER
41	1926	warrior	war-DOER
42	1522	open	opening-NOUN.TO.VERB
43	2966	memory	remember-ACT.OF
44	2982	death	die-ACT.OF
45	1427	dead	die-RESULT.OF.DOING
46	2472	killer	kill-DOER
47	1044	vendor	sell-DOER
48	1043	sale	sell
49	85	economic	economy-RELATING.TO
50	667	strength	strong-QUALITY.OF.BEING
51	675	possibility	possible-QUALITY.OF.BEING
52	2940	decision	decide-ACT.OF
53	1525	driver	drive-DOER
54	715	truth	true-QUALITY.OF.BEING
55	691	difference	different-QUALITY.OF.BEING
56	2941	agreement	agree-ACT.OF
57	759	central	center-HAVING.QUALITY.OF
58	773	lucky	luck-HAVING.QUALITY.OF
59	2974	cost	cost:v-ACT.OF
60	857	expensive	cost:n-HAVING.QUALITY.OF
61	2956	description	describe-ACT.OF
62	3013	suggestion	suggest-ACT.OF
63	946	personal	person-RELATING.TO
64	1739	simply	simple-ADVERB
65	2960	choice	choose-ACT.OF
66	2999	defense	defend-ACT.OF
67	2838	behavior	behave-ACT.OF
68	1391	quickly	quick-ADVERB
69	672	foreigner	foreign-QUALITY.OF.BEING
70	2305	recently	late-ADVERB
71	1931	usually	usual-ADVERB
72	2991	movement	move-ACT.OF
73	1831	artist	art-DOER
74	2975	response	respond-ACT.OF
75	2895	treatment	treat-ACT.OF
76	2961	protection	protect-ACT.OF
77	698	sadness	sad-QUALITY.OF.BEING
78	651	happiness	happy-QUALITY.OF.BEING
79	2942	preparation	prepare-ACT.OF
80	666	success	successful-QUALITY.OF.BEING
81	2980	argument	argue-ACT.OF
82	711	ability	able-QUALITY.OF.BEING
83	2967	recognition	recognize-ACT.OF
84	2964	growth	grow-ACT.OF
85	2996	loss	lose-ACT.OF
86	2158	religious	religion-RELATING.TO
87	2994	election	elect-ACT.OF
88	1480	fail	failure-NOUN.TO.VERB
89	2946	analysis	analyze-ACT.OF
90	2965	arrival	arrive-ACT.OF
91	674	skill	skilled-QUALITY.OF.BEING
92	1560	clearly	clear-ADVERB
93	3008	discussion	discuss-ACT.OF
94	230	hot	heat-HAVING.QUALITY.OF
95	2959	proof	prove-ACT.OF
96	1456	legal	law-RELATING.TO
97	2521	final	finish-RESULT.OF.DOING
98	374	farmer	farm-DOER
99	849	scientist	science-DOER
100	1092	visitor	visit:v-DOER
101	830	spelling	spell-PRODUCT.OF
102	855	painful	pain-HAVING.QUALITY.OF
103	661	width	wide-QUALITY.OF.BEING
104	655	height	high-QUALITY.OF.BEING
105	3012	flight	fly-ACT.OF
106	47	politician	politics-DOER
107	49	political	politics-RELATING.TO
108	2537	weigh	weight-NOUN.TO.VERB
109	839	heavy	weight-HAVING.QUALITY.OF
110	1216	suddenly	sudden-ADVERB
111	2963	discovery	discover-ACT.OF
112	669	distance	distant-QUALITY.OF.BEING
113	833	golden	gold-HAVING.QUALITY.OF
114	3010	division	divide-ACT.OF
115	2902	poet	poem-DOER
116	851	dirty	dirt-HAVING.QUALITY.OF
117	2603	broken	break:v-RESULT.OF.DOING
118	1073	accompany	company-NOUN.TO.VERB
119	717	darkness	dark-QUALITY.OF.BEING
120	2365	natural	nature-RELATING.TO
121	3009	destruction	destroy-ACT.OF
122	692	anger	angry-QUALITY.OF.BEING
123	852	sexual	sex:n-HAVING.QUALITY.OF
124	853	homosexual	sexual same
125	1616	runner	run-DOER
126	136	florist	flower-DOER
127	804	greedy	greed-HAVING.QUALITY.OF
128	2976	settlement (village)	settle-ACT.OF
129	1603	sailor	sail:v-DOER
130	2955	feeling	feel_(perceive;_sense)-ACT.OF
131	1188	dancer	dance:v-DOER
132	2489	sing	song-NOUN.TO.VERB
133	2488	singer	song-DOER
134	647	fertility	fertile-QUALITY.OF.BEING
135	716	subtlety	subtle-QUALITY.OF.BEING
136	658	irony	ironic-QUALITY.OF.BEING
137	120	oral	mouth-RELATING.TO
138	745	anxious	anxiety-HAVING.QUALITY.OF
139	847	psychology	science mind
140	848	psychologist	psychology-DOER
141	2575	excite	excitement-NOUN.TO.VERB
142	776	risky	risk-HAVING.QUALITY.OF
143	777	dangerous	danger-HAVING.QUALITY.OF
144	2479	painter	paint-DOER
145	1973	gardener	garden-DOER
146	1529	cafe	shop coffee
147	1612	armory	weapon-PLACE.OF
148	2831	locksmith	lock:n-DOER
149	196	drugstore	drug-PLACE.OF
150	938	grocer	vegetable-PLACE.OF
151	1753	technological	technology-RELATING.TO
152	834	evident	evidence-HAVING.QUALITY.OF
153	898	product (item made)	produce_(manufacture)-PRODUCT.OF
154	2885	offensive	offend-TENDING.TO
155	579	graveyard	grave-PLACE.OF
156	2983	hearing	hear-ACT.OF
157	2418	winery	wine-PLACE.OF
158	2134	puppy	dog-DIM
159	2132	kitten	cat-DIM
160	1068	mansion	house-AUG
161	1471	prisoner	prison-DOER
162	735	silent	silence-HAVING.QUALITY.OF
163	236	frost	freeze-PRODUCT.OF
164	656	perfection	perfect-QUALITY.OF.BEING
165	1322	careful	care-TENDING.TO
166	2953	pleasure	please:v-ACT.OF
167	755	messy	mess-HAVING.QUALITY.OF
168	760	bloody	blood-HAVING.QUALITY.OF
169	2972	reflection	reflect-ACT.OF
170	842	confident	confidence-HAVING.QUALITY.OF
171	2512	criminal	crime-DOER
172	1595	medical	medicine-RELATING.TO
173	856	proud	pride-HAVING.QUALITY.OF
174	721	assassin	assassinate-DOER
175	1156	certainly	certain-ADVERB
176	316	exactly	exact-ADVERB
177	2970	circulation	circulate-ACT.OF
178	2858	existence	exist-ACT.OF
179	110	conquer	conquest-NOUN.TO.VERB
180	1214	trader	trade:v-DOER
181	3006	advertisement	advertise-ACT.OF
182	2377	library	book:n-PLACE.OF
183	779	factory	make:v-PLACE.OF
184	2336	manager	manage-DOER
185	2522	finally	final-ADVERB
186	2957	intervention	intervene-ACT.OF
187	2990	repetition	repeat-ACT.OF
188	1702	player	play-DOER
189	436	dealer	deal-DOER
190	2608	reserve	reservation-NOUN.TO.VERB
191	971	reverse	reversal-NOUN.TO.VERB
192	126	academic	academy-RELATING.TO
193	1376	infection	infect-PRODUCT.OF
194	756	furious	fury-HAVING.QUALITY.OF
195	2954	appearance (act of appearing)	appear-ACT.OF
196	566	boring	bore-TENDING.TO
197	2345	authorize	authority-NOUN.TO.VERB
198	818	reasonable	reason-HAVING.QUALITY.OF
199	2160	logical	logic-RELATING.TO
200	2022	sticky	stick:v-TENDING.TO
201	2308	employer	employ-DOER
202	1235	previously	previous-ADVERB
203	2777	ruler	rule:v-DOER
204	229	especially	special-ADVERB
205	2984	entrance	enter-ACT.OF
206	1763	organization	organize-PRODUCT.OF
207	310	shiny	shine-TENDING.TO
208	686	tension	tense:adj-QUALITY.OF.BEING
209	1681	suspicious	suspect-RESULT.OF.DOING
210	2978	victory	win-ACT.OF
211	1453	probably	probable-ADVERB
212	665	absence	absent-QUALITY.OF.BEING
213	982	tourist	travel:v-DOER
214	718	moisture	moist-QUALITY.OF.BEING
215	899	building	build-PRODUCT.OF
216	2985	emphasis	emphasize-ACT.OF
217	460	guilty	blame-RESULT.OF.DOING
218	2908	permission	allow-ACT.OF
219	342	criticize	critique-NOUN.TO.VERB
220	343	critical	criticize-TENDING.TO
221	967	insurance	secure-PRODUCT.OF
222	2103	judge	judge-DOER
223	216	complex	complicate-RESULT.OF.DOING
224	2839	action (movement)	act-ACT.OF
225	1394	certificate	certify-PRODUCT.OF
226	3014	pressure	push:v-ACT.OF
227	1781	leader	head
228	2947	exam	examine-ACT.OF
229	400	sewer	drain:v-PRODUCT.OF
230	129	internal	interior-RELATING.TO
231	2968	explanation	explain-ACT.OF
232	1129	dentist	doctor tooth
233	1066	court (of law)	house trial
234	1897	toe	finger foot
235	2089	future	time next
236	556	wool	fur sheep
237	1467	eyelid	lid eye
238	1597	eyelash	hair eye
239	572	eyeball	ball eye
240	1465	winter	season cold
241	1957	village	town small
242	765	branch (tree part)	arm tree
243	1933	cake	bread sweet
244	2692	restaurant	meal-PLACE.OF
245	1067	brothel	house whore
246	2172	menu	list food
247	583	middle class	class middle
248	582	lower class	class low
249	159	ocean	lake mother
250	2441	beach	shore sea
251	2115	romance	love big
252	2796	midnight	night middle
253	2590	essence	quality real
254	846	astronomy	science star
255	2376	notebook	book:n note
256	1262	citizen	member country_(nation)
257	845	geography	science earth
258	1338	populate	population-NOUN.TO.VERB
259	732	ham	leg pig
260	2194	prototype	type:n father
261	271	backpack	bag back
262	2807	necklace	chain neck
263	781	foil	paper metal
264	161	coconut	nut milk
265	2412	earring	curl ear
266	2614	dusk	down sun
267	2453	fingerprint	print:v finger
268	1924	crusade	war holy
269	118	lipstick	lip red
270	2380	rainbow	arc sky
271	1834	razor	blade shave
272	2118	fox	dog yellow
273	1664	agony	emotion flame
274	1001	glacier	river ice
275	1962	peninsula	island half
276	1958	resort	village holiday
277	2328	morning	noon before
278	710	fun	fun:adj-QUALITY.OF.BEING
279	789	hate	hate:v
280	2995	value	value:v-ACT.OF
281	2155	joint	join:v
282	1634	record	record_(written_account)-NOUN.TO.VERB
283	1800	life (living organism)	live:v-PRODUCT.OF
284	685	fat (bodily substance)	fat:adj-QUALITY.OF.BEING
285	2007	history	story long
286	751	hungry	hunger-HAVING.QUALITY.OF
287	643	name	name:n
288	866	offer	offer:n-NOUN.TO.VERB
289	2862	cut	cut:v-PRODUCT.OF
290	2317	experience	experience:v
291	2948	control	control:v-ACT.OF
292	2864	rate	rate:v
293	626	hope	hope:v
294	825	drawing	draw-PRODUCT.OF
295	532	cause	cause:v
296	557	pubic hair	fur sex:n
297	2780	hint	hint:v
298	186	decade	year ten
299	762	have sex	make sex:n
300	888	laugh	laugh:v
301	1949	guess	guess:v
302	301	drink	drink:v
303	2520	end	finish
304	1504	flirtatious	flirt-TENDING.TO
305	1037	container	contain-DOER
306	791	bright	light:v-HAVING.QUALITY.OF
307	2998	return	return:v-ACT.OF
308	1981	help	help:v
309	2977	start	start:v-ACT.OF
310	2759	test	test:v-ACT.OF
311	2848	place	place:n
312	1655	fight	fight:v
313	1644	lie	lie:v
314	1645	liar	lie:v-DOER
315	2185	sleep	sleep:v
316	1951	dream	dream:n
317	2782	footprint	press foot
318	2868	beak	nose bird
319	589	throat	pipe air
320	782	comfortable	comfort-HAVING.QUALITY.OF
321	83	crack	crack:n
322	1608	damage	damage:v-PRODUCT.OF
323	2034	owner	own-DOER
324	811	relationship	relate-PRODUCT.OF
325	2326	respect	respect:v
326	545	snow	snow:n
327	1890	cauldron	pot-AUG
328	2429	roof	top house
329	2110	sock	shoe-DIM
330	1821	trunk (large box)	box-AUG
331	2121	cheap	market-DIM
332	2919	ancient	old-AUG
333	1782	skull	head hard
334	1989	attractive	attract-TENDING.TO
335	705	interrupt	between-break:v
336	1053	up	up:adv
337	172	detention	detain-PRODUCT.OF
338	2915	elevation	elevate-PRODUCT.OF
339	2765	glasses	glass eye
340	2417	excuse	excuse:v
341	841	bleed	blood-NOUN.TO.VERB
342	1183	abuse	abuse:n-NOUN.TO.VERB
343	2247	research	research:n
344	478	athlete	sport-DOER
345	1975	order	order:n-NOUN.TO.VERB
346	1801	wildlife	life_(living_organism) animal
347	3011	kiss	kiss:v-ACT.OF
\.


--
-- Data for Name: derivation_part; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.derivation_part (derivation_id, part_order, part_kind, base_lexeme_id, ref_text) FROM stdin;
1	1	base	1250	this:dem
2	1	base	2295	that:dem
3	1	base	2740	what:det
4	1	base	722	which:det
5	1	base	416	clean:adj
6	1	base	895	work_(be_employed):v
7	1	base	330	change:v
8	1	base	276	use:v
9	1	base	1320	care:v
10	1	base	2987	report:v
11	1	base	1351	need_(require):v
12	1	base	2685	support:v
13	1	base	450	plan:n
14	1	base	1232	answer:v
15	1	base	2294	nation
15	2	affix	\N	RELATING.TO
16	1	base	1997	culture
16	2	affix	\N	RELATING.TO
17	1	base	327	study:v
17	2	affix	\N	ACT.OF
18	1	base	1674	fashion
18	2	affix	\N	HAVING.QUALITY.OF
19	1	base	2361	civilized
19	2	affix	\N	QUALITY.OF.BEING
20	1	base	1449	law
20	2	affix	\N	DOER
21	1	base	485	cook:v
21	2	affix	\N	DOER
22	1	base	824	write
22	2	affix	\N	DOER
23	1	base	1909	friend
23	2	affix	\N	HAVING.QUALITY.OF
24	1	base	180	think
24	2	affix	\N	ACT.OF
25	1	base	1211	know_(a_fact)
25	2	affix	\N	PRODUCT.OF
26	1	base	528	violent
26	2	affix	\N	QUALITY.OF.BEING
27	1	base	97	school
27	2	affix	\N	DOER
28	1	base	2788	youth
28	2	affix	\N	HAVING.QUALITY.OF
29	1	base	1154	sick
29	2	affix	\N	QUALITY.OF.BEING
30	1	base	1726	beautiful
30	2	affix	\N	QUALITY.OF.BEING
31	1	base	2383	government
31	2	affix	\N	NOUN.TO.VERB
32	1	base	2627	belief
32	2	affix	\N	NOUN.TO.VERB
33	1	base	223	long
33	2	affix	\N	QUALITY.OF.BEING
34	1	base	2183	serve
34	2	affix	\N	ACT.OF
35	1	base	2464	powerful
35	2	affix	\N	QUALITY.OF.BEING
36	1	base	800	love:v
36	2	affix	\N	DOER
37	1	base	2499	meeting
37	2	affix	\N	NOUN.TO.VERB
38	1	base	1956	city
38	2	affix	\N	HAVING.QUALITY.OF
39	1	base	1632	health
39	2	affix	\N	HAVING.QUALITY.OF
40	1	base	2346	hunt:v
40	2	affix	\N	DOER
41	1	base	1923	war
41	2	affix	\N	DOER
42	1	base	1521	opening
42	2	affix	\N	NOUN.TO.VERB
43	1	base	1008	remember
43	2	affix	\N	ACT.OF
44	1	base	1426	die
44	2	affix	\N	ACT.OF
45	1	base	1426	die
45	2	affix	\N	RESULT.OF.DOING
46	1	base	2471	kill
46	2	affix	\N	DOER
47	1	base	1042	sell
47	2	affix	\N	DOER
48	1	base	1042	sell
49	1	base	84	economy
49	2	affix	\N	RELATING.TO
50	1	base	956	strong
50	2	affix	\N	QUALITY.OF.BEING
51	1	base	1384	possible
51	2	affix	\N	QUALITY.OF.BEING
52	1	base	127	decide
52	2	affix	\N	ACT.OF
53	1	base	1524	drive
53	2	affix	\N	DOER
54	1	base	2593	true
54	2	affix	\N	QUALITY.OF.BEING
55	1	base	1968	different
55	2	affix	\N	QUALITY.OF.BEING
56	1	base	152	agree
56	2	affix	\N	ACT.OF
57	1	base	725	center
57	2	affix	\N	HAVING.QUALITY.OF
58	1	base	1307	luck
58	2	affix	\N	HAVING.QUALITY.OF
59	1	base	1217	cost:v
59	2	affix	\N	ACT.OF
60	1	base	2974	cost:n
60	2	affix	\N	HAVING.QUALITY.OF
61	1	base	539	describe
61	2	affix	\N	ACT.OF
62	1	base	2779	suggest
62	2	affix	\N	ACT.OF
63	1	base	945	person
63	2	affix	\N	RELATING.TO
64	1	base	1738	simple
64	2	affix	\N	ADVERB
65	1	base	619	choose
65	2	affix	\N	ACT.OF
66	1	base	2039	defend
66	2	affix	\N	ACT.OF
67	1	base	203	behave
67	2	affix	\N	ACT.OF
68	1	base	1390	quick
68	2	affix	\N	ADVERB
69	1	base	1133	foreign
69	2	affix	\N	QUALITY.OF.BEING
70	1	base	2304	late
70	2	affix	\N	ADVERB
71	1	base	1930	usual
71	2	affix	\N	ADVERB
72	1	base	1623	move
72	2	affix	\N	ACT.OF
73	1	base	1827	art
73	2	affix	\N	DOER
74	1	base	1232	respond
74	2	affix	\N	ACT.OF
75	1	base	396	treat
75	2	affix	\N	ACT.OF
76	1	base	653	protect
76	2	affix	\N	ACT.OF
77	1	base	2161	sad
77	2	affix	\N	QUALITY.OF.BEING
78	1	base	264	happy
78	2	affix	\N	QUALITY.OF.BEING
79	1	base	165	prepare
79	2	affix	\N	ACT.OF
80	1	base	935	successful
80	2	affix	\N	QUALITY.OF.BEING
81	1	base	1403	argue
81	2	affix	\N	ACT.OF
82	1	base	2357	able
82	2	affix	\N	QUALITY.OF.BEING
83	1	base	1008	recognize
83	2	affix	\N	ACT.OF
84	1	base	904	grow
84	2	affix	\N	ACT.OF
85	1	base	1853	lose
85	2	affix	\N	ACT.OF
86	1	base	2156	religion
86	2	affix	\N	RELATING.TO
87	1	base	1786	elect
87	2	affix	\N	ACT.OF
88	1	base	1479	failure
88	2	affix	\N	NOUN.TO.VERB
89	1	base	180	analyze
89	2	affix	\N	ACT.OF
90	1	base	1003	arrive
90	2	affix	\N	ACT.OF
91	1	base	1329	skilled
91	2	affix	\N	QUALITY.OF.BEING
92	1	base	416	clear
92	2	affix	\N	ADVERB
93	1	base	1041	discuss
93	2	affix	\N	ACT.OF
94	1	base	1342	heat
94	2	affix	\N	HAVING.QUALITY.OF
95	1	base	614	prove
95	2	affix	\N	ACT.OF
96	1	base	1449	law
96	2	affix	\N	RELATING.TO
97	1	base	2519	finish
97	2	affix	\N	RESULT.OF.DOING
98	1	base	373	farm
98	2	affix	\N	DOER
99	1	base	844	science
99	2	affix	\N	DOER
100	1	base	1091	visit:v
100	2	affix	\N	DOER
101	1	base	829	spell
101	2	affix	\N	PRODUCT.OF
102	1	base	2876	pain
102	2	affix	\N	HAVING.QUALITY.OF
103	1	base	622	wide
103	2	affix	\N	QUALITY.OF.BEING
104	1	base	502	high
104	2	affix	\N	QUALITY.OF.BEING
105	1	base	1916	fly
105	2	affix	\N	ACT.OF
106	1	base	46	politics
106	2	affix	\N	DOER
107	1	base	46	politics
107	2	affix	\N	RELATING.TO
108	1	base	2536	weight
108	2	affix	\N	NOUN.TO.VERB
109	1	base	2536	weight
109	2	affix	\N	HAVING.QUALITY.OF
110	1	base	1215	sudden
110	2	affix	\N	ADVERB
111	1	base	437	discover
111	2	affix	\N	ACT.OF
112	1	base	1034	distant
112	2	affix	\N	QUALITY.OF.BEING
113	1	base	2400	gold
113	2	affix	\N	HAVING.QUALITY.OF
114	1	base	886	divide
114	2	affix	\N	ACT.OF
115	1	base	2901	poem
115	2	affix	\N	DOER
116	1	base	2723	dirt
116	2	affix	\N	HAVING.QUALITY.OF
117	1	base	2601	break:v
117	2	affix	\N	RESULT.OF.DOING
118	1	base	1072	company
118	2	affix	\N	NOUN.TO.VERB
119	1	base	2654	dark
119	2	affix	\N	QUALITY.OF.BEING
120	1	base	2363	nature
120	2	affix	\N	RELATING.TO
121	1	base	2471	destroy
121	2	affix	\N	ACT.OF
122	1	base	1985	angry
122	2	affix	\N	QUALITY.OF.BEING
123	1	base	2786	sex:n
123	2	affix	\N	HAVING.QUALITY.OF
124	1	base	852	sexual
124	2	base	1207	same
125	1	base	1615	run
125	2	affix	\N	DOER
126	1	base	135	flower
126	2	affix	\N	DOER
127	1	base	1810	greed
127	2	affix	\N	HAVING.QUALITY.OF
128	1	base	1238	settle
128	2	affix	\N	ACT.OF
129	1	base	1602	sail:v
129	2	affix	\N	DOER
130	1	base	530	feel_(perceive;_sense)
130	2	affix	\N	ACT.OF
131	1	base	1187	dance:v
131	2	affix	\N	DOER
132	1	base	2487	song
132	2	affix	\N	NOUN.TO.VERB
133	1	base	2487	song
133	2	affix	\N	DOER
134	1	base	200	fertile
134	2	affix	\N	QUALITY.OF.BEING
135	1	base	2643	subtle
135	2	affix	\N	QUALITY.OF.BEING
136	1	base	577	ironic
136	2	affix	\N	QUALITY.OF.BEING
137	1	base	117	mouth
137	2	affix	\N	RELATING.TO
138	1	base	337	anxiety
138	2	affix	\N	HAVING.QUALITY.OF
139	1	base	844	science
139	2	base	442	mind
140	1	base	847	psychology
140	2	affix	\N	DOER
141	1	base	2574	excitement
141	2	affix	\N	NOUN.TO.VERB
142	1	base	1336	risk
142	2	affix	\N	HAVING.QUALITY.OF
143	1	base	1336	danger
143	2	affix	\N	HAVING.QUALITY.OF
144	1	base	2314	paint
144	2	affix	\N	DOER
145	1	base	71	garden
145	2	affix	\N	DOER
146	1	base	1193	shop
146	2	base	2509	coffee
147	1	base	1105	weapon
147	2	affix	\N	PLACE.OF
148	1	base	2829	lock:n
148	2	affix	\N	DOER
149	1	base	192	drug
149	2	affix	\N	PLACE.OF
150	1	base	936	vegetable
150	2	affix	\N	PLACE.OF
151	1	base	1752	technology
151	2	affix	\N	RELATING.TO
152	1	base	2409	evidence
152	2	affix	\N	HAVING.QUALITY.OF
153	1	base	897	produce_(manufacture)
153	2	affix	\N	PRODUCT.OF
154	1	base	2884	offend
154	2	affix	\N	TENDING.TO
155	1	base	578	grave
155	2	affix	\N	PLACE.OF
156	1	base	1459	hear
156	2	affix	\N	ACT.OF
157	1	base	2415	wine
157	2	affix	\N	PLACE.OF
158	1	base	2117	dog
158	2	affix	\N	DIM
159	1	base	1952	cat
159	2	affix	\N	DIM
160	1	base	1065	house
160	2	affix	\N	AUG
161	1	base	1470	prison
161	2	affix	\N	DOER
162	1	base	218	silence
162	2	affix	\N	HAVING.QUALITY.OF
163	1	base	235	freeze
163	2	affix	\N	PRODUCT.OF
164	1	base	504	perfect
164	2	affix	\N	QUALITY.OF.BEING
165	1	base	1320	care
165	2	affix	\N	TENDING.TO
166	1	base	369	please:v
166	2	affix	\N	ACT.OF
167	1	base	553	mess
167	2	affix	\N	HAVING.QUALITY.OF
168	1	base	840	blood
168	2	affix	\N	HAVING.QUALITY.OF
169	1	base	1151	reflect
169	2	affix	\N	ACT.OF
170	1	base	2662	confidence
170	2	affix	\N	HAVING.QUALITY.OF
171	1	base	2511	crime
171	2	affix	\N	DOER
172	1	base	192	medicine
172	2	affix	\N	RELATING.TO
173	1	base	2939	pride
173	2	affix	\N	HAVING.QUALITY.OF
174	1	base	720	assassinate
174	2	affix	\N	DOER
175	1	base	1155	certain
175	2	affix	\N	ADVERB
176	1	base	315	exact
176	2	affix	\N	ADVERB
177	1	base	1075	circulate
177	2	affix	\N	ACT.OF
178	1	base	792	exist
178	2	affix	\N	ACT.OF
179	1	base	109	conquest
179	2	affix	\N	NOUN.TO.VERB
180	1	base	1213	trade:v
180	2	affix	\N	DOER
181	1	base	2538	advertise
181	2	affix	\N	ACT.OF
182	1	base	2375	book:n
182	2	affix	\N	PLACE.OF
183	1	base	761	make:v
183	2	affix	\N	PLACE.OF
184	1	base	2335	manage
184	2	affix	\N	DOER
185	1	base	2521	final
185	2	affix	\N	ADVERB
186	1	base	549	intervene
186	2	affix	\N	ACT.OF
187	1	base	1604	repeat
187	2	affix	\N	ACT.OF
188	1	base	1407	play
188	2	affix	\N	DOER
189	1	base	435	deal
189	2	affix	\N	DOER
190	1	base	2607	reservation
190	2	affix	\N	NOUN.TO.VERB
191	1	base	970	reversal
191	2	affix	\N	NOUN.TO.VERB
192	1	base	97	academy
192	2	affix	\N	RELATING.TO
193	1	base	1375	infect
193	2	affix	\N	PRODUCT.OF
194	1	base	574	fury
194	2	affix	\N	HAVING.QUALITY.OF
195	1	base	388	appear
195	2	affix	\N	ACT.OF
196	1	base	565	bore
196	2	affix	\N	TENDING.TO
197	1	base	2344	authority
197	2	affix	\N	NOUN.TO.VERB
198	1	base	2159	reason
198	2	affix	\N	HAVING.QUALITY.OF
199	1	base	2159	logic
199	2	affix	\N	RELATING.TO
200	1	base	1880	stick:v
200	2	affix	\N	TENDING.TO
201	1	base	2307	employ
201	2	affix	\N	DOER
202	1	base	1234	previous
202	2	affix	\N	ADVERB
203	1	base	2776	rule:v
203	2	affix	\N	DOER
204	1	base	228	special
204	2	affix	\N	ADVERB
205	1	base	1483	enter
205	2	affix	\N	ACT.OF
206	1	base	1762	organize
206	2	affix	\N	PRODUCT.OF
207	1	base	309	shine
207	2	affix	\N	TENDING.TO
208	1	base	1649	tense:adj
208	2	affix	\N	QUALITY.OF.BEING
209	1	base	1680	suspect
209	2	affix	\N	RESULT.OF.DOING
210	1	base	1343	win
210	2	affix	\N	ACT.OF
211	1	base	1452	probable
211	2	affix	\N	ADVERB
212	1	base	924	absent
212	2	affix	\N	QUALITY.OF.BEING
213	1	base	981	travel:v
213	2	affix	\N	DOER
214	1	base	2817	moist
214	2	affix	\N	QUALITY.OF.BEING
215	1	base	761	build
215	2	affix	\N	PRODUCT.OF
216	1	base	1510	emphasize
216	2	affix	\N	ACT.OF
217	1	base	459	blame
217	2	affix	\N	RESULT.OF.DOING
218	1	base	2199	allow
218	2	affix	\N	ACT.OF
219	1	base	341	critique
219	2	affix	\N	NOUN.TO.VERB
220	1	base	342	criticize
220	2	affix	\N	TENDING.TO
221	1	base	966	secure
221	2	affix	\N	PRODUCT.OF
222	1	base	127	judge
222	2	affix	\N	DOER
223	1	base	214	complicate
223	2	affix	\N	RESULT.OF.DOING
224	1	base	733	act
224	2	affix	\N	ACT.OF
225	1	base	1393	certify
225	2	affix	\N	PRODUCT.OF
226	1	base	2781	push:v
226	2	affix	\N	ACT.OF
227	1	base	1780	head
228	1	base	180	examine
228	2	affix	\N	ACT.OF
229	1	base	399	drain:v
229	2	affix	\N	PRODUCT.OF
230	1	base	128	interior
230	2	affix	\N	RELATING.TO
231	1	base	1041	explain
231	2	affix	\N	ACT.OF
232	1	base	1128	doctor
232	2	base	2378	tooth
233	1	base	1065	house
233	2	base	221	trial
234	1	base	1896	finger
234	2	base	731	foot
235	1	base	2088	time
235	2	base	1392	next
236	1	base	555	fur
236	2	base	1399	sheep
237	1	base	1466	lid
237	2	base	1569	eye
238	1	base	1283	hair
238	2	base	1569	eye
239	1	base	571	ball
239	2	base	1569	eye
240	1	base	1464	season
240	2	base	1648	cold
241	1	base	1956	town
241	2	base	2891	small
242	1	base	764	arm
242	2	base	2495	tree
243	1	base	1932	bread
243	2	base	2248	sweet
244	1	base	2691	meal
244	2	affix	\N	PLACE.OF
245	1	base	1065	house
245	2	base	515	whore
246	1	base	2171	list
246	2	base	41	food
247	1	base	581	class
247	2	base	1712	middle
248	1	base	581	class
248	2	base	1626	low
249	1	base	158	lake
249	2	base	25	mother
250	1	base	2440	shore
250	2	base	1126	sea
251	1	base	800	love
251	2	base	1571	big
252	1	base	2795	night
252	2	base	1712	middle
253	1	base	2589	quality
253	2	base	412	real
254	1	base	844	science
254	2	base	1170	star
255	1	base	2375	book:n
255	2	base	284	note
256	1	base	1261	member
256	2	base	2294	country_(nation)
257	1	base	844	science
257	2	base	786	earth
258	1	base	1337	population
258	2	affix	\N	NOUN.TO.VERB
259	1	base	731	leg
259	2	base	906	pig
260	1	base	2193	type:n
260	2	base	1355	father
261	1	base	269	bag
261	2	base	1294	back
262	1	base	2806	chain
262	2	base	2544	neck
263	1	base	780	paper
263	2	base	51	metal
264	1	base	160	nut
264	2	base	157	milk
265	1	base	2411	curl
265	2	base	1130	ear
266	1	base	2188	down
266	2	base	2164	sun
267	1	base	2452	print:v
267	2	base	1896	finger
268	1	base	1923	war
268	2	base	2223	holy
269	1	base	117	lip
269	2	base	1813	red
270	1	base	2379	arc
270	2	base	1707	sky
271	1	base	784	blade
271	2	base	2912	shave
272	1	base	2117	dog
272	2	base	281	yellow
273	1	base	1663	emotion
273	2	base	547	flame
274	1	base	1000	river
274	2	base	486	ice
275	1	base	1961	island
275	2	base	1885	half
276	1	base	1957	village
276	2	base	2892	holiday
277	1	base	2327	noon
277	2	base	2467	before
278	1	base	2265	fun:adj
278	2	affix	\N	QUALITY.OF.BEING
279	1	base	788	hate:v
280	1	base	1808	value:v
280	2	affix	\N	ACT.OF
281	1	base	2154	join:v
282	1	base	1633	record_(written_account)
282	2	affix	\N	NOUN.TO.VERB
283	1	base	1799	live:v
283	2	affix	\N	PRODUCT.OF
284	1	base	1543	fat:adj
284	2	affix	\N	QUALITY.OF.BEING
285	1	base	2006	story
285	2	base	223	long
286	1	base	453	hunger
286	2	affix	\N	HAVING.QUALITY.OF
287	1	base	642	name:n
288	1	base	861	offer:n
288	2	affix	\N	NOUN.TO.VERB
289	1	base	2861	cut:v
289	2	affix	\N	PRODUCT.OF
290	1	base	2316	experience:v
291	1	base	205	control:v
291	2	affix	\N	ACT.OF
292	1	base	2863	rate:v
293	1	base	625	hope:v
294	1	base	824	draw
294	2	affix	\N	PRODUCT.OF
295	1	base	531	cause:v
296	1	base	555	fur
296	2	base	2786	sex:n
297	1	base	2779	hint:v
298	1	base	185	year
298	2	base	603	ten
299	1	base	761	make
299	2	base	2786	sex:n
300	1	base	887	laugh:v
301	1	base	1948	guess:v
302	1	base	300	drink:v
303	1	base	2519	finish
304	1	base	1503	flirt
304	2	affix	\N	TENDING.TO
305	1	base	1036	contain
305	2	affix	\N	DOER
306	1	base	1515	light:v
306	2	affix	\N	HAVING.QUALITY.OF
307	1	base	2005	return:v
307	2	affix	\N	ACT.OF
308	1	base	1980	help:v
309	1	base	1339	start:v
309	2	affix	\N	ACT.OF
310	1	base	26	test:v
310	2	affix	\N	ACT.OF
311	1	base	2847	place:n
312	1	base	1654	fight:v
313	1	base	1643	lie:v
314	1	base	1643	lie:v
314	2	affix	\N	DOER
315	1	base	2184	sleep:v
316	1	base	1950	dream:n
317	1	base	286	press
317	2	base	731	foot
318	1	base	2867	nose
318	2	base	1195	bird
319	1	base	588	pipe
319	2	base	2559	air
320	1	base	1410	comfort
320	2	affix	\N	HAVING.QUALITY.OF
321	1	base	82	crack:n
322	1	base	1607	damage:v
322	2	affix	\N	PRODUCT.OF
323	1	base	2033	own
323	2	affix	\N	DOER
324	1	base	810	relate
324	2	affix	\N	PRODUCT.OF
325	1	base	2325	respect:v
326	1	base	544	snow:n
327	1	base	1889	pot
327	2	affix	\N	AUG
328	1	base	879	top
328	2	base	1065	house
329	1	base	148	shoe
329	2	affix	\N	DIM
330	1	base	1820	box
330	2	affix	\N	AUG
331	1	base	992	market
331	2	affix	\N	DIM
332	1	base	2918	old
332	2	affix	\N	AUG
333	1	base	1780	head
333	2	base	398	hard
334	1	base	1988	attract
334	2	affix	\N	TENDING.TO
335	1	base	704	between
335	2	base	2601	break:v
336	1	base	1052	up:adv
337	1	base	171	detain
337	2	affix	\N	PRODUCT.OF
338	1	base	2914	elevate
338	2	affix	\N	PRODUCT.OF
339	1	base	2764	glass
339	2	base	1569	eye
340	1	base	2416	excuse:v
341	1	base	840	blood
341	2	affix	\N	NOUN.TO.VERB
342	1	base	1182	abuse:n
342	2	affix	\N	NOUN.TO.VERB
343	1	base	2246	research:n
344	1	base	477	sport
344	2	affix	\N	DOER
345	1	base	1974	order:n
345	2	affix	\N	NOUN.TO.VERB
346	1	base	1800	life_(living_organism)
346	2	base	1519	animal
347	1	base	2661	kiss:v
347	2	affix	\N	ACT.OF
\.


--
-- Data for Name: dim_date; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.dim_date (date_key, day, year, month, iso_week) FROM stdin;
\.


--
-- Data for Name: dim_model; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.dim_model (model_id, provider, model_name) FROM stdin;
\.


--
-- Data for Name: dim_prompt; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.dim_prompt (prompt_id, version, template_hash) FROM stdin;
\.


--
-- Data for Name: fact_translation; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.fact_translation (translation_id, date_key, lang_id, model_id, prompt_id, direction, retrieval_enabled, source_text, output_text, latency_ms, tokens_in, tokens_out, oov_count, e2_accuracy, e3_roundtrip) FROM stdin;
\.


--
-- Data for Name: grammar_rule; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.grammar_rule (rule_id, lang_id, rule_key, kind, concept_tags, doc, source_hash) FROM stdin;
1	1	NOUN.PLURAL	affix	{noun,plural}	{"pos": "noun", "features": {"category": "plural"}, "allomorphs": [{"if": "#V", "ipa": "otn", "position": "prefix"}, {"ipa": "otna", "else": true, "position": "prefix"}], "source_section": "Nouns"}	2a287a07ef72561ca665545665a1860ebafb654e
2	1	PRON.SET	pronoun_set	{pronoun}	{"1PL": {"acc": "ji", "nom": "ni"}, "1SG": {"acc": "ⁿdik", "nom": "kid"}, "2PL": {"acc": "eᵑg", "nom": "ʦi"}, "2SG": {"acc": "waᵐb", "nom": "lus"}, "3PL": {"acc": "i", "nom": "ho"}, "3SG.F": {"acc": "higʧ", "nom": "kanx"}, "3SG.M": {"acc": "ka", "nom": "wu"}}	b8d2dcb2cf43609cf35ced785fd25c54db19f3d5
3	1	POSS.DET.SET	possessive_set	{possessive,determiner}	{"1PL": "lo", "1SG": "kigʧ", "2PL": "xug", "2SG": "o", "3PL": "no", "3SG.F": "ka", "3SG.M": "ⁿdi"}	b7f6d48d3a1e7b94efd61ebbd2cae4198e26a272
4	1	NOUN.POSSESSIVE	affix	{noun,possessive}	{"pos": "noun", "features": {"category": "possessive"}, "allomorphs": [{"ipa": "we", "position": "prefix"}], "source_section": "Possession"}	8eed6fd458f65142fa038c9a0724f2a978126dbb
5	1	ADJ.COMPARATIVE	affix	{adj,comparative}	{"pos": "adj", "features": {"category": "comparative"}, "allomorphs": [{"if": "#V", "ipa": "h", "position": "prefix"}, {"ipa": "hi", "else": true, "position": "prefix"}], "source_section": "Adjectives"}	22824548186039af6d0a6bc44df154f33a406666
6	1	ADJ.SUPERLATIVE	affix	{adj,superlative}	{"pos": "adj", "features": {"category": "superlative"}, "allomorphs": [{"if": "#V", "ipa": "n", "position": "prefix"}, {"ipa": "ni", "else": true, "position": "prefix"}], "source_section": "Adjectives"}	b0118b4719af39d3f85cbb6e7863d15c8ede5223
7	1	VERB.PRESENT.1SG	affix	{verb,present,1sg,agreement}	{"pos": "verb", "features": {"tense": "present", "person_number": "1SG"}, "allomorphs": [{"ipa": "ʧa", "position": "prefix"}], "source_section": "Verbs"}	9e79d7718de578485e16ff27a6aee9d26094a450
8	1	VERB.PAST.1SG	affix	{verb,past,1sg,agreement}	{"pos": "verb", "features": {"tense": "past", "person_number": "1SG"}, "allomorphs": [{"if": "#V", "ipa": "ⁿd", "position": "prefix"}, {"ipa": "ⁿdi", "else": true, "position": "prefix"}], "source_section": "Verbs"}	1ca16d17b1d069e65fddc9fb605647b8ef5bb11e
9	1	VERB.PRESENT.2SG	affix	{verb,present,2sg,agreement}	{"pos": "verb", "features": {"tense": "present", "person_number": "2SG"}, "allomorphs": [{"if": "#V", "ipa": "ʦ", "position": "prefix"}, {"ipa": "ʦe", "else": true, "position": "prefix"}], "source_section": "Verbs"}	4fe6f334396a6cd92e41eaf0a4b2797dd4fcc53a
10	1	VERB.PAST.2SG	affix	{verb,past,2sg,agreement}	{"pos": "verb", "features": {"tense": "past", "person_number": "2SG"}, "allomorphs": [{"ipa": "ʦu", "position": "prefix"}], "source_section": "Verbs"}	654cd68814bdeea26d8dbb4da3c95bd1bfa73b93
11	1	VERB.PRESENT.3SG	affix	{verb,present,3sg,agreement}	{"pos": "verb", "features": {"tense": "present", "person_number": "3SG"}, "allomorphs": [{"ipa": "ge", "position": "prefix"}], "source_section": "Verbs"}	019341d8fc1e3a43ab4592dde7ef3ea77484c95a
12	1	VERB.PAST.3SG	affix	{verb,past,3sg,agreement}	{"pos": "verb", "features": {"tense": "past", "person_number": "3SG"}, "allomorphs": [{"if": "#V", "ipa": "h", "position": "prefix"}, {"ipa": "he", "else": true, "position": "prefix"}], "source_section": "Verbs"}	8a69e6faffbba6ed9b5646fa1ed816a22867c4f9
13	1	VERB.PRESENT.1PL	affix	{verb,present,1pl,agreement}	{"pos": "verb", "features": {"tense": "present", "person_number": "1PL"}, "allomorphs": [{"ipa": "i", "position": "prefix"}], "source_section": "Verbs"}	929e00df0f382c1547221437a1d5b1ee4fd1dc8e
14	1	VERB.PAST.1PL	affix	{verb,past,1pl,agreement}	{"pos": "verb", "features": {"tense": "past", "person_number": "1PL"}, "allomorphs": [{"ipa": "ᵑge", "position": "prefix"}], "source_section": "Verbs"}	d890969065518b586488e9cb5517b7690db75f94
15	1	VERB.PRESENT.2PL	affix	{verb,present,2pl,agreement}	{"pos": "verb", "features": {"tense": "present", "person_number": "2PL"}, "allomorphs": [{"if": "#V", "ipa": "ʧ", "position": "prefix"}, {"ipa": "ʧe", "else": true, "position": "prefix"}], "source_section": "Verbs"}	f385d300c7a7adba075eebe0c21068407313e0a3
16	1	VERB.PAST.2PL	affix	{verb,past,2pl,agreement}	{"pos": "verb", "features": {"tense": "past", "person_number": "2PL"}, "allomorphs": [{"if": "#V", "ipa": "itk", "position": "prefix"}, {"ipa": "itki", "else": true, "position": "prefix"}], "source_section": "Verbs"}	8b2232125a82b4a6d9e6dec3db24c7af25d3adc0
17	1	VERB.PRESENT.3PL	affix	{verb,present,3pl,agreement}	{"pos": "verb", "features": {"tense": "present", "person_number": "3PL"}, "allomorphs": [{"if": "#V", "ipa": "n", "position": "prefix"}, {"ipa": "na", "else": true, "position": "prefix"}], "source_section": "Verbs"}	0270886deaf871b3f1b14ad05128a99bb6127827
18	1	VERB.PAST.3PL	affix	{verb,past,3pl,agreement}	{"pos": "verb", "features": {"tense": "past", "person_number": "3PL"}, "allomorphs": [{"if": "#V", "ipa": "w", "position": "prefix"}, {"ipa": "wu", "else": true, "position": "prefix"}], "source_section": "Verbs"}	666087e402e84e945f39c5b0f3258befa938e0b5
19	1	VERB.FUTURE	particle	{verb,future}	{"pos": "verb", "features": {"category": "future"}, "allomorphs": [{"ipa": "ᵐba", "position": "before_verb"}], "source_section": "Verbs"}	8f7f762aa58ece834adda200b1239684c31b4cc0
20	1	VERB.PROGRESSIVE	particle	{verb,progressive}	{"pos": "verb", "features": {"category": "progressive"}, "allomorphs": [{"ipa": "ᵐbils", "position": "before_verb"}], "source_section": "Verbs"}	0aad2b5da0528655643c22acd9acd9c51992a69a
21	1	VERB.PERFECT	affix	{verb,perfect}	{"pos": "verb", "features": {"category": "perfect"}, "allomorphs": [{"ipa": "ju", "position": "prefix"}], "source_section": "Verbs"}	ed0cd623d2ad71fe4b853a1feb3fb4638060b6f8
44	1	COLLISION.hi	collision	{collision}	{"ipa": "hi", "lexemes": ["hi 'feel (perceive; sense)'", "hi 'feel (sense by touch)'"], "affix_rules": ["ADJ.COMPARATIVE"]}	a7c9f0c5b411e6ab6b63e058facf59fbb847d992
22	1	VERB.PASSIVE	affix	{verb,passive}	{"pos": "verb", "features": {"category": "passive"}, "allomorphs": [{"if": "#V", "ipa": "j", "position": "prefix"}, {"ipa": "ji", "else": true, "position": "prefix"}], "source_section": "Verbs"}	0bfb8dfaa88eaffde089ea858b13181b348ca6a4
23	1	VERB.IMPERATIVE	affix	{verb,imperative}	{"pos": "verb", "features": {"category": "imperative"}, "allomorphs": [{"ipa": "e", "position": "prefix"}], "source_section": "Verbs"}	781146d8de7454dfe17d59fd094caf39fdc9ec54
24	1	VERB.QUESTION	affix	{verb,question}	{"pos": "verb", "features": {"category": "question"}, "allomorphs": [{"ipa": "ⁿda", "position": "prefix"}], "source_section": "Verbs"}	aa130bfeb36b5604df8aacdc679f92f25a7fa06c
25	1	DER.ADVERB	affix	{derivation,adverb}	{"features": {"derivation": "ADVERB"}, "allomorphs": [{"if": "V#", "ipa": "sk", "position": "suffix"}, {"ipa": "isk", "else": true, "position": "suffix"}]}	75139524fc78ea3af4782fe4d18ac97ac4874c7e
26	1	DER.QUALITY.OF.BEING	affix	{derivation,quality.of.being}	{"features": {"derivation": "QUALITY.OF.BEING"}, "allomorphs": [{"ipa": "hu", "position": "prefix"}]}	ec4305a6897b400de579afcb9ed6344a74f5c8ac
27	1	DER.TO.MAKE	affix	{derivation,to.make}	{"features": {"derivation": "TO.MAKE"}, "allomorphs": [{"ipa": "esk", "position": "suffix"}]}	ea70db750413fd18a8f64f5b07baf32ed3067e7a
28	1	DER.HAVING.QUALITY.OF	affix	{derivation,having.quality.of}	{"features": {"derivation": "HAVING.QUALITY.OF"}, "allomorphs": [{"ipa": "i", "position": "prefix"}]}	ed3f8cafc55c3471300e602942a20fcb1238f64a
29	1	DER.RELATING.TO	affix	{derivation,relating.to}	{"features": {"derivation": "RELATING.TO"}, "allomorphs": [{"ipa": "ujt", "position": "suffix"}]}	af44c113b58b6aadb69b5f372754800a20cfe6c8
30	1	DER.NOUN.TO.VERB	affix	{derivation,noun.to.verb}	{"features": {"derivation": "NOUN.TO.VERB"}, "allomorphs": [{"ipa": "oʦ", "position": "suffix"}]}	6b631005bf210013977f14c504332a90d0b7ff8b
31	1	DER.RESULT.OF.DOING	affix	{derivation,result.of.doing}	{"features": {"derivation": "RESULT.OF.DOING"}, "allomorphs": [{"ipa": "ilp", "position": "suffix"}]}	789a7b89155efb93795182917197789bd636f9d7
32	1	DER.TENDING.TO	affix	{derivation,tending.to}	{"features": {"derivation": "TENDING.TO"}, "allomorphs": [{"ipa": "i", "position": "suffix"}]}	9609113df242ec28edde032aafc602018a6e2078
33	1	DER.ACT.OF	affix	{derivation,act.of}	{"features": {"derivation": "ACT.OF"}, "allomorphs": [{"if": "#V", "ipa": "j", "position": "prefix"}, {"ipa": "ju", "else": true, "position": "prefix"}]}	77d66035df5ac7acfbbd176c5afef10e7166c6a7
34	1	DER.PRODUCT.OF	affix	{derivation,product.of}	{"features": {"derivation": "PRODUCT.OF"}, "allomorphs": [{"if": "V#", "ipa": "k", "position": "suffix"}, {"ipa": "ik", "else": true, "position": "suffix"}]}	ec749a981845eb6f3c2178af597d586da0f170a0
35	1	DER.DOER	affix	{derivation,doer}	{"features": {"derivation": "DOER"}, "allomorphs": [{"if": "V#", "ipa": "lʧ", "position": "suffix"}, {"ipa": "ulʧ", "else": true, "position": "suffix"}]}	68c187e5f353a4f1a549776cedbf9cc5e26d4b36
36	1	DER.PLACE.OF	affix	{derivation,place.of}	{"features": {"derivation": "PLACE.OF"}, "allomorphs": [{"if": "V#", "ipa": "k", "position": "suffix"}, {"ipa": "uk", "else": true, "position": "suffix"}]}	d35532158fcf5f9810cbc90b6b35125bb969be07
37	1	DER.DIM	affix	{derivation,dim}	{"features": {"derivation": "DIM"}, "allomorphs": [{"ipa": "no", "position": "prefix"}]}	369913c040bc2871f058bdd6456cb248fecd5ac9
38	1	DER.AUG	affix	{derivation,aug}	{"features": {"derivation": "AUG"}, "allomorphs": [{"if": "V#", "ipa": "dja", "position": "suffix"}, {"ipa": "edja", "else": true, "position": "suffix"}]}	0224854e0aeb8823e26bb6e5051c71a26ce6e24c
39	1	ORTHOGRAPHY	orthography	{orthography}	{"conditions": {"#V": "stem begins with a vowel", "V#": "stem ends with a vowel"}, "ipa_to_spelling": [["j", "y"], ["ⁿd", "nd"], ["ᵑg", "ng"], ["ᵐb", "mb"], ["ʧ", "ch"], ["ʦ", "ts"], ["x", "kh"]]}	cfd7afd235b26c10d167105b06120fd51fd4fd8e
40	1	TYPOLOGY	typology	{typology}	{"notes": {"Verbs": ["Yopowi uses a standalone particle word for future tense:", "Progressive aspect", "The progressive aspect refers to actions that are happening at the time of speaking, such as ‘I am learning’.", "Yopowi uses a standalone particle word for progressive:", "Perfect aspect", "The perfect aspect in English is exemplified in ‘I have learned the lesson’,", "which expresses an event that took place before the time spoken", "but which has an effect on or is in some way still relevant to the present.", "Yopowi uses an affix for the perfect aspect:", "Passive voice", "The passive voice refers allows speakers to omit who is doing the verb.", "For example, the sentence ‘The lesson was learned’ does not say who learned the lesson,", "which contrasts with active voice: ‘He learned the lesson’.", "Yopowi uses an affix for the passive voice:", "Imperative mood", "The imperative mood is used for commands or requests.", "English has no affix for commands and requests, we simply say the verb, e.g. \\"learn!\\"", "Yopowi uses an affix for the imperative mood:", "Questions", "Yopowi uses an affix on the verb to form questions:"], "Articles": ["Yopowi has no definite article ‘the’, or indefinite article ‘a’."], "Possession": ["Yopowi marks the the possessor of the noun with an affix.", "E.g. dogʼs bone."]}, "articles": "none", "adjective": "after_noun", "adposition": "postposition", "word_order": "S-V-IO-O", "number_base": 10}	93d743c2a5ebac261e8f75ecabcc547b8fa52472
41	1	COLLISION.e	collision	{collision}	{"ipa": "e", "lexemes": ["e 'something'"], "affix_rules": ["VERB.IMPERATIVE"]}	fe0bb5358d3266f1335f20adbf3a2f779e7af935
42	1	COLLISION.esk	collision	{collision}	{"ipa": "esk", "lexemes": ["esk 'brown'", "esk 'orange'", "esk 'yellow'"], "affix_rules": ["DER.TO.MAKE"]}	ac408c48ac14d6e92e58106e9778e220ab71c06b
43	1	COLLISION.ge	collision	{collision}	{"ipa": "ge", "lexemes": ["ge 'either'", "ge 'or'"], "affix_rules": ["VERB.PRESENT.3SG"]}	377bd55787e00b6b8a47098143950361e27bcf9e
45	1	COLLISION.hu	collision	{collision}	{"ipa": "hu", "lexemes": ["hu 'test'", "hu 'try (test out)'"], "affix_rules": ["DER.QUALITY.OF.BEING"]}	8a5ee5dbd83cd951735f148b6b74492dec321908
46	1	COLLISION.i	collision	{collision}	{"ipa": "i", "lexemes": ["i 'them'", "i 'which'"], "affix_rules": ["DER.HAVING.QUALITY.OF", "DER.TENDING.TO", "VERB.PRESENT.1PL"]}	32530f78f362c669e3f93fef8aeff5a8e181b7ac
47	1	COLLISION.ik	collision	{collision}	{"ipa": "ik", "lexemes": ["ik 'brace'", "ik 'build'", "ik 'construct'", "ik 'establish'", "ik 'evoke'", "ik 'induce'", "ik 'make'", "ik 'prepare'", "ik 'rehearse'", "ik 'train'"], "affix_rules": ["DER.PRODUCT.OF"]}	583ccd5648e2de485c6aff1bb70b94571304b3fd
48	1	COLLISION.ilp	collision	{collision}	{"ipa": "ilp", "lexemes": ["ilp 'exist'"], "affix_rules": ["DER.RESULT.OF.DOING"]}	cd99f5790b1c142b3b0a5fcca884005d9cb75a37
49	1	COLLISION.isk	collision	{collision}	{"ipa": "isk", "lexemes": ["isk 'below'", "isk 'under'"], "affix_rules": ["DER.ADVERB"]}	997a4843beef9853e740658a7153e68a9018b820
50	1	COLLISION.ji	collision	{collision}	{"ipa": "ji", "lexemes": ["yi 'us'", "yi 'who'", "yi 'whom'"], "affix_rules": ["VERB.PASSIVE"]}	23b96da8d0206168197f32d1c94d7dac5263941b
51	1	COLLISION.ju	collision	{collision}	{"ipa": "ju", "lexemes": ["yu 'ask (invite)'"], "affix_rules": ["DER.ACT.OF", "VERB.PERFECT"]}	e2c23df4d5c768df38626890dbb76da25adf0cb0
52	1	COLLISION.na	collision	{collision}	{"ipa": "na", "lexemes": ["na 'many'"], "affix_rules": ["VERB.PRESENT.3PL"]}	522ab364bbb5858c7dc25f2633b03725259d4942
53	1	COLLISION.ni	collision	{collision}	{"ipa": "ni", "lexemes": ["ni 'put (place)'", "ni 'put on'", "ni 'we'"], "affix_rules": ["ADJ.SUPERLATIVE"]}	cd67225fe45d919c8af1c591d0f9c914c8619afb
54	1	COLLISION.no	collision	{collision}	{"ipa": "no", "lexemes": ["no 'social'", "no 'their'"], "affix_rules": ["DER.DIM"]}	84625ebaec111e59b3b6ff9eb2dfe3d93691095f
55	1	COLLISION.otn	collision	{collision}	{"ipa": "otn", "lexemes": ["otn 'screw'"], "affix_rules": ["NOUN.PLURAL"]}	a9e87f6ec84dbeba42e972017ba2e0e5f92f0f56
56	1	COLLISION.oʦ	collision	{collision}	{"ipa": "oʦ", "lexemes": ["ots 'persist'", "ots 'remain'", "ots 'stay'"], "affix_rules": ["DER.NOUN.TO.VERB"]}	f2295cf684b9c9e2a02fc929b2e4f7b1916d0fe7
57	1	COLLISION.uk	collision	{collision}	{"ipa": "uk", "lexemes": ["uk 'inside'"], "affix_rules": ["DER.PLACE.OF"]}	25facf92a0eafd1d6a906974b29de4d8a01415e1
58	1	COLLISION.ulʧ	collision	{collision}	{"ipa": "ulʧ", "lexemes": ["ulch 'crime'", "ulch 'felony'"], "affix_rules": ["DER.DOER"]}	77e12aea5a84920b20f2edbebb3fa169a3ff3e8e
59	1	COLLISION.we	collision	{collision}	{"ipa": "we", "lexemes": ["we 'most'"], "affix_rules": ["NOUN.POSSESSIVE"]}	0d35b60e3f5a8e94ed221d72fb2ed673cf3821d6
60	1	COLLISION.wu	collision	{collision}	{"ipa": "wu", "lexemes": ["wu 'he'", "wu 'hundred'", "wu 'it (m.)'"], "affix_rules": ["VERB.PAST.3PL"]}	12ac82f2176663646b4afcd29b8fc0080d523dbd
61	1	COLLISION.ʦe	collision	{collision}	{"ipa": "ʦe", "lexemes": ["tse 'against'"], "affix_rules": ["VERB.PRESENT.2SG"]}	72e81ccf3e9065c499f732bab977005d4d513a93
62	1	COLLISION.ʦu	collision	{collision}	{"ipa": "ʦu", "lexemes": ["tsu 'demonstrate'", "tsu 'show'"], "affix_rules": ["VERB.PAST.2SG"]}	43cd281803d293d22a906f12c4ae5a82991a0164
63	1	COLLISION.ʧa	collision	{collision}	{"ipa": "ʧa", "lexemes": ["cha 'nine'"], "affix_rules": ["VERB.PRESENT.1SG"]}	f9cbec09dfa636791688bd486054616039c4af75
64	1	COLLISION.ʧe	collision	{collision}	{"ipa": "ʧe", "lexemes": ["che 'academy'", "che 'school'"], "affix_rules": ["VERB.PRESENT.2PL"]}	db113dd6b0b1bad43c28512494ef5033cacc32dd
65	1	COLLISION.ᵐba	collision	{collision}	{"ipa": "ᵐba", "lexemes": ["mba 'shall'", "mba 'should'"], "affix_rules": ["VERB.FUTURE"]}	08655b84087c235d30d8d4dd550ab62f57a7da40
66	1	COLLISION.ᵑge	collision	{collision}	{"ipa": "ᵑge", "lexemes": ["nge 'ill'", "nge 'sick'", "nge 'unwell'"], "affix_rules": ["VERB.PAST.1PL"]}	be9077f59f80321253a00aed4811e95d792fde78
67	1	COLLISION.ⁿda	collision	{collision}	{"ipa": "ⁿda", "lexemes": ["nda 'call (request the attendance of)'"], "affix_rules": ["VERB.QUESTION"]}	7a8c7305c485ab2409111e15e29b4cb3409b64ed
68	1	COLLISION.ⁿdi	collision	{collision}	{"ipa": "ⁿdi", "lexemes": ["ndi 'his'", "ndi 'item'", "ndi 'matter (substance; material)'", "ndi 'object'", "ndi 'stuff'", "ndi 'thing'"], "affix_rules": ["VERB.PAST.1SG"]}	9975bc73e36c46bf45684515e725047a6b390a8e
\.


--
-- Data for Name: lang; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.lang (lang_id, code, name, source_meta, created_at) FROM stdin;
1	yopowi	Yopowi	{"files": ["data/conlang/YopowiDictionary.csv", "data/conlang/Yopowi.vulgar", "data/conlang/YopowiSupplement.csv"], "file_sha1": {"data/conlang/Yopowi.vulgar": "0847f3632a1ffab9cfb84ebc8f7265651c3735a1", "data/conlang/YopowiDictionary.csv": "79fad57ecf66b1a313a22fec7fd765f4cdf048c4", "data/conlang/YopowiSupplement.csv": "f9a87dc792061217af3619e170a471035f9515f1"}, "ingested_at": "2026-10-28T20:15:44.053749+00:00", "vulgar_version": "14.4.3"}	2026-10-28 20:15:44.053749+00
\.


--
-- Data for Name: lexeme; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.lexeme (lexeme_id, lang_id, spelling, ipa, pos_code, raw_english, sense_count, is_derived, source, source_row_hash) FROM stdin;
1550	1	lus	lus	pron	you	1	f	vulgar	d5ee4578dc46a6b9aa991f547c7c5c9d1c0ef399
2153	1	nuk	nuk	n	fur	1	f	vulgar	0450ecd46d13ae3630bd56763da942bfa4fabf7f
2485	1	ubn	ubn	n	stand	1	f	vulgar	ef8a7cf536a304da7dcad6db7b0d3372a303ed26
2949	1	yuchta	ˈjuʧta	v	skate	1	f	vulgar	4ee5b91c54e2c7e99b572b07ae616aaa7df1c471
1	1	ab	ab	v	affect; influence; persuade	3	f	vulgar	85112cdcb0288de94a77fa8ed133202b561ea863
2	1	abbig	ˈabbig	n	button (pushbutton); knob	2	f	vulgar	4be0ead4fc18ff17ad6ea6368a0c5bed79951760
3	1	abn	abn	det	much	1	f	vulgar	060591923ad8346cd80d9211939369f915da8ea5
4	1	ach	aʧ	v	vanish; disappear	2	f	vulgar	fc1fa04f6e23895434138b9746605cbb5d733e36
5	1	achi	ˈaʧi	adj	blonde	1	f	vulgar	151efcf55555f5df336a476cca3a8e2c5226cff7
6	1	achowpu	aˈʧowpu	n	boat; ship; raft; yacht	4	f	vulgar	f5176c6df78ce9410c873bdadaafa730d8acada3
7	1	achtik	ˈaʧtik	adv	there	1	f	vulgar	2674116e8be8b039c3eca7c3a22c0af98c3d6b84
8	1	ad	ad	n	doll; puppet	2	f	vulgar	3cc7d5a03934904af6b7dcf0911c3b6866daa647
9	1	adn	adn	n	instrument; equipment; fixture	3	f	vulgar	254a61faddd3cc13c7030c5c47bc193ae72178f5
10	1	agi	ˈagi	v	lick	1	f	vulgar	898e1d9c449dd1feab77038d18a02cf3395b4d37
11	1	agu	ˈagu	n	salad	1	f	vulgar	3f97c8899c91a70abb8717b8f3e03ed3ff55ae13
12	1	ahbou	ahˈbou	n	hangover	1	f	vulgar	1eb69d3fb57f0440a75350a03fee8356b7eb3fb3
13	1	ahe	ˈahe	n	whiskey	1	f	vulgar	c0f7d49be9976d181fe5d7494b7f43bc2a105ba1
14	1	ahkatn	ˈahkatn	v	glance	1	f	vulgar	979aaa8514b3d96a88fe57e408cd051ee7458959
15	1	aho	ˈaho	n	breast; chest	2	f	vulgar	8ec9a25f1b63eef358dbbf48b1a631231118b507
16	1	ahos	ˈahos	pron	none	1	f	vulgar	e03641d482545578182b904fff938efdb7848c56
17	1	ahoumb	aˈhouᵐb	adj	buxom	1	f	vulgar	1ba33fd9ee1f2c1df1d10fe3822cf27e61811e49
18	1	ahweb	ˈahweb	v	soak; drench; saturate; irrigate; marinate	5	f	vulgar	67a9b95b497ce9a8d4b3050654563899580e14b7
19	1	ak	ak	n	bulb (plant root)	1	f	vulgar	66424f9fb67bfc02817acf6ca5a77a2c8cf0a39d
20	1	akak	ˈakak	v	supply; cater	2	f	vulgar	adb2d26ac411d1d8225d0b95cc0a65b21043010b
21	1	akh	ax	v	modify	1	f	vulgar	e36ec2be0cfc3c93a4878a90ef532db57defd0a8
22	1	akhga	ˈaxga	n	hobby	1	f	vulgar	c8f3624eef9be8c67b9a09d00768f17e0886750f
23	1	akhu	ˈakhu	n	umbrella	1	f	vulgar	6326de50df6a7bd082dcd6325a82c41f17fa7332
24	1	akhuch	ˈakhuʧ	n	discount	1	f	vulgar	a3a60f0fd299973ac115b1b96e6412ee2dfbc5e9
25	1	al	al	n	mother	1	f	vulgar	ddd1c2744790074d4e390aa2022e9b8a06d9a752
26	1	alb	alb	v	test	1	f	vulgar	58d36155ab3e3f3e09b816e76c8d01cfe10eb5ff
27	1	albi	ˈalbi	det	each	1	f	vulgar	3b5cf6397c5f6a73c1ab2d31ee581a1efe32d1b5
28	1	alkh	alx	n	horizon; panorama	2	f	vulgar	64eb5094fe47823ac8a8e5aca0cd4ed5e98860b3
29	1	alki	ˈalki	v	emit; discharge	2	f	vulgar	c9d849e3438570f30957b07b4eb029c911edcc43
30	1	all	all	adj	nice	1	f	vulgar	1a836dc03a9378c0a03f2d7056ef704a35cf8764
31	1	als	als	n	paw; hoof	2	f	vulgar	4172a180df566dd68bae5d54774caf6758d9177d
32	1	alt	alt	n	stall; kiosk	2	f	vulgar	edba5ca4eea93400e5eec676a9e43d14586eb663
33	1	amb	aᵐb	n	bee	1	f	vulgar	3407c3512f9833e886800ed39d609dbe05e95653
34	1	and	aⁿd	v	convince	1	f	vulgar	54d525da57b2af83f68677f97106ad192c713738
35	1	anda	ˈanda	v	wake; wake up; get up	3	f	vulgar	4bfda8b3ecbf50182aee9c3a7cd81118c20ef226
36	1	ande	ˈaⁿde	v	stalk	1	f	vulgar	1ae4c674051d13d919424fef0197ea74d18e7c0b
37	1	ang	aᵑg	n	pattern; style; rhythm	3	f	vulgar	e26b9ffd4baebadcaf8064325f667d8cc3bd5fd1
38	1	angull	ˈangull	v	allocate	1	f	vulgar	4b9c8141ee392e6ad49eae396b8ed230395a5c69
39	1	ankh	anx	n	leisure; recreation	2	f	vulgar	4e3671eb874da6b4fdd9ee1eb8c49f20c08176ed
40	1	ans	ans	n	course (direction of travel); direction (way)	2	f	vulgar	4a48c445a64f1832c40d24c8756e911df670d9c3
41	1	anw	anw	n	food; cuisine	2	f	vulgar	10c21144ee43dd2a8c989ae6d6f4a80e9e958ee1
42	1	anwe	ˈanwe	n	buffalo	1	f	vulgar	b1b75aba1ac1e2900544fa166c272a6bde04dc41
43	1	anya	ˈanja	n	gum	1	f	vulgar	9bae6d9ad013646e1275e4087d71141da980ea6c
44	1	apa	ˈapa	n	clothes; clothing	2	f	vulgar	ab3c1f5660ae08a5979b79502a06ef0282260eef
45	1	atchotsle	atˈʧoʦle	n	angle	1	f	vulgar	064302f6cdd5cc99774ae8170f3c8b73639d9fd6
46	1	ati	ˈati	n	politics	1	f	vulgar	ddc91bb696b9072c4427baec48c31b8e4b40961e
47	1	atilch	ˈatilʧ	n	politician	1	t	vulgar	eca7b7999c4d08d2426014c9fea78515922b9c98
48	1	atimb	ˈatiᵐb	n	linguistics	1	f	vulgar	06783ab6d701f9ffdfc676b4964e2b2c31e56ae4
49	1	atiuyt	aˈtiujt	adj	political	1	t	vulgar	3cf212f45c04aff324efb8ee26d01e06e442a290
50	1	atn	atn	adj	distinct; apparent; unique	3	f	vulgar	3d8f56fdb73986f8705b422083ddb97f964edcf1
51	1	atna	ˈatna	n	rock; stone; jewel; gem; metal	5	f	vulgar	caf8e8dc45557deda5920e1b9aaff6d465c7a2c3
52	1	ats	aʦ	v	detect	1	f	vulgar	24f5ed8a356bbf2f5faf5f18fb415d8b5029b95c
53	1	atti	ˈatti	n	hurdle	1	f	vulgar	eb1575be24427484d0ceb1e37ddbceb2adb7d795
54	1	atyilt	ˈatjilt	n	gun; rifle; firearm	3	f	vulgar	6a785b5a498f7785084d1a14899345814dec5654
55	1	awch	awʧ	n	table; desk	2	f	vulgar	5d1e964527663c16f27280d821d366ce5695fd5b
56	1	awkosk	ˈawkosk	n	debt	1	f	vulgar	0f40da84b488fea187f5737d338158dd33b8ed18
57	1	aws	aws	adj	specific; definite; particular	3	f	vulgar	77d544344308d110b0350772a1eebcb76c7db8f4
58	1	awsonnu	awˈsonnu	n	comedy; humor	2	f	vulgar	7fd3d3e025ebb337684020ef72deda69f9aafd93
59	1	awsuseld	awˈsuseld	adj	naive; innocent	2	f	vulgar	4f293c6b06eb9075a9b0bc31a525fda8b7ad9439
60	1	aygo	ˈajgo	n	prejudice; bias	2	f	vulgar	97f21b6a39035c5519a74c35e1d1068e24f700aa
61	1	ayinw	ˈajinw	n	liquor	1	f	vulgar	4b8a4c778a79497ee2fcd1408d579f374fe59cce
62	1	ayk	ajk	n	pile; heap	2	f	vulgar	72aaf8c8b90df179dcf1d433666e750d707a1461
63	1	aynald	ˈajnald	v	access	1	f	vulgar	b150f4efbfb5f9694e3b0c7eac6941863c32e3c7
64	1	ayt	ajt	v	snap	1	f	vulgar	065e95c449d731502857da9777a97c17982e3d4b
65	1	aytond	ˈajtoⁿd	v	linger	1	f	vulgar	b8e722245415917165ad98e46369d49ce45f657b
66	1	cha	ʧa	num	nine	1	f	vulgar	804ba75904372ae61b4e450eeee6a0f2dcc6f59d
67	1	chad	ʧad	n	lease	1	f	vulgar	369c444a03ce9ca10bebcab57593b4e665255f6c
68	1	chag	ʧag	v	assume; presume; deduce	3	f	vulgar	7b74305aa049ce3674f254a67694f5cac0c1d53d
69	1	chagch	ʧagʧ	n	echo	1	f	vulgar	c7c09779edea1ebcc95ab91c343ec941c3a9a6ef
70	1	chagdisk	ˈʧagdisk	adv	ever	1	f	vulgar	ebb2c669a490ca50c7e8e598a5728f9be712f867
71	1	chaghi	ˈʧaghi	n	field; country (rural area); pasture; garden	4	f	vulgar	cac122386cc3f0464499bf0e76082aada81279d6
72	1	chahach	ˈʧahaʧ	n	treason	1	f	vulgar	782fe83887edba5186a7b34f739d81cde50fb399
73	1	chahilu	ʧaˈhilu	v	frown	1	f	vulgar	93aec8464c736cd5297e1d233713119efbd30088
74	1	chak	ʧak	n	valley; canyon	2	f	vulgar	18d599807e8cd06724adac10a6439a696f316a6c
75	1	chakh	ʧax	n	shrub; bush	2	f	vulgar	3b8d5ce79610a907379d6d41033d4d49f197c681
76	1	chakha	ˈʧaxa	n	saliva	1	f	vulgar	3bed52450f5c32aa78a21e076e878558b5255cbd
77	1	chalch	ʧalʧ	n	stripe; strip; ribbon	3	f	vulgar	0957b48a4be494a9f075324cd0d72b86ff3ea846
78	1	chald	ʧald	n	knight	1	f	vulgar	39e1e9c412010e34d93eb2604708ddb50c861eae
79	1	chall	ʧall	n	rhetoric	1	f	vulgar	a6dc73ead678382d57ad90632e47beb7fba5a447
80	1	chalp	ʧalp	n	habit; ritual	2	f	vulgar	0bba27a4e160d05612e93f0cea5d43bccc75de5d
81	1	chaltsi	ˈʧalʦi	n	axis; axle	2	f	vulgar	36c79daf65cc901a4536e57810474661268342f4
82	1	chando	ˈʧaⁿdo	n	crack	1	f	vulgar	7bbfb8fee54d644446aa712703bd8db28ca138b8
83	1	chando	ˈʧaⁿdo	v	crack	1	t	vulgar	92d469657fda51ed8ab026acf9b189087ca64a3a
84	1	chang	ʧaᵑg	n	economy	1	f	vulgar	23b50b0f41c0ef4707d084953449cbe672fc5370
85	1	changuyt	ˈʧaᵑgujt	adj	economic	1	t	vulgar	a40601faadff847b9d3aa08defc5939e2376d700
86	1	chans	ʧans	v	identify; point out; establish; diagnose	4	f	vulgar	6f2c8766d39bbd9fc0daadfa85f1ed856d7c81f5
87	1	chanw	ʧanw	n	salt	1	f	vulgar	9de60ff10964b8750bd12c5b36fed6381cd9c4e8
88	1	chast	ʧast	n	rake	1	f	vulgar	7afdfe1af817a72cae8e821ac2e4620540c94487
89	1	chaswo	ˈʧaswo	n	compost; fertilizer	2	f	vulgar	16bdad674666e5e917ece06675747bd61e3b8acb
90	1	chati	ˈʧati	v	count; calculate	2	f	vulgar	a8f33dbe0a763ad640899f3ce1f8605cd15a4bc3
91	1	chatsnu	ˈʧaʦnu	v	stack	1	f	vulgar	47fd9675ca660bfe074738135bf70067fbadc643
92	1	chaws	ʧaws	n	vampire	1	f	vulgar	499e753c173016e94b9bbb1e21c2ebfd0e050b42
93	1	chayl	ʧajl	v	create; found	2	f	vulgar	f54449ba9a96232d70966a3f8614854adafc1131
94	1	chayla	ˈʧajla	adj	precious; rare	2	f	vulgar	5251a0cdfd6a13b5aee178daabf92b99f36a57c5
95	1	chayle	ˈʧajle	n	male; guy	2	f	vulgar	dfd03eca824050fded74cb7f5470066e533216d5
96	1	chayu	ˈʧaju	v	roast	1	f	vulgar	cade851e660c4e896fd619870d1a71b76bf77976
97	1	che	ʧe	n	school; academy	2	f	vulgar	f935ddfb5ca2abae61560145abea99bdf8a574d8
98	1	cheb	ʧeb	n	mountain	1	f	vulgar	cf06a1c050cae737cd352273c51086c29c828ce5
99	1	chech	ʧeʧ	n	job; task	2	f	vulgar	f0cb4a7fcb2a067f80f970fbca69b39bf7e8cba0
100	1	ched	ʧed	v	merge	1	f	vulgar	eecb8ba909b5c0932fc46b9b151c53113462f8a5
101	1	chedinchas	ʧeˈdinʧas	n	liquid	1	f	vulgar	230d475767d880a5c6f868098cf8a33f3b6521b1
102	1	chedye	ˈʧedje	v	continue; keep (continue); remain; persist	4	f	vulgar	61b155fbe9ed46804df051749c9613808f6fea2a
103	1	chehalt	ˈʧehalt	n	bridge	1	f	vulgar	84c4b3be8110d35465cb6c94adc5026215c7778a
104	1	chehbe	ˈʧehbe	v	watch; monitor; spectate	3	f	vulgar	6539d72bd164a2a93bd6626c2852af97168ccfb9
105	1	chehlaytu	ʧeˈhlajtu	n	label	1	f	vulgar	1e97d15fa03d6392dfc0c6115a6db0c5f8034c8c
106	1	chehwu	ˈʧehwu	n	suburb	1	f	vulgar	c27e3a167f65b2dfe9bf4a2eebd854e18d12cf72
107	1	chei	ˈʧei	n	horn; penis (slang)	2	f	vulgar	93dd20a581ceadf7973835de2621244523c891a7
108	1	chekh	ʧex	v	yank; jerk; tug	3	f	vulgar	8d7ec3e49713ef404fcfe4b575f185bce0ac7f36
109	1	chekha	ˈʧexa	n	conquest	1	f	vulgar	7391eacb55ae651b73dcd7cfe2504dcd02c4db1d
110	1	chekhaots	ʧeˈxaoʦ	v	conquer	1	t	vulgar	9c9fc5f1ab6a9d111d9ff8ecbe68c31d7bfee244
111	1	chel	ʧel	n	darling	1	f	vulgar	a3c47e7395479e448682ab500c157a0d791b3f34
112	1	chelch	ʧelʧ	v	prefer	1	f	vulgar	fd841101715da1a21d045e424072da41fb2134a2
113	1	chelch	ʧelʧ	n	teacher	1	t	vulgar	f6f82fa6af5852b981c4f9da51415c0b769b25c3
114	1	chelchayl	ˈʧelʧajl	n	thunder	1	f	vulgar	0478d1b02175be6cb969426e070e8988ced0090f
115	1	chelkh	ʧelx	v	kidnap	1	f	vulgar	b0ef7bae0e955d5fba4f4aa708f9553ba0701f80
116	1	chell	ʧell	v	exert	1	f	vulgar	143af3f4287984730585bec26b0aa00edd63a363
117	1	cheng	ʧeᵑg	n	mouth; lip	2	f	vulgar	8874fdd753ab33abe220ea597a5dccdecc21099c
118	1	cheng ndikhu	ʧeᵑg ˈⁿdixu	n	lipstick	1	t	vulgar	55bda356c7ca9477114b0e7cd8cd241d9ba75b63
119	1	chengid	ˈʧeᵑgid	v	chat	1	f	vulgar	33ddd456a138f7e7785b39860dd4b01cbbd22b3c
120	1	chenguyt	ˈʧeᵑgujt	adj	oral	1	t	vulgar	086c88924f67e436df807c48aa83542d9f5c621d
121	1	cheni	ˈʧeni	v	satisfy; indulge	2	f	vulgar	152c8d698db6a1c4290793fe4123b250047e5c92
122	1	chepni	ˈʧepni	v	encounter	1	f	vulgar	6fe5fe887f8d76c3589cec893b99d267bf948620
123	1	chesk	ʧesk	n	staff	1	f	vulgar	f7358ab8e1cc7eca47a34018ad7102ff74c9297e
124	1	chest	ʧest	n	almond	1	f	vulgar	36c651ec6d4319211447d2b6f0f32f83bb76939d
125	1	chetn	ʧetn	v	shudder; shiver	2	f	vulgar	eb854f717205fc12bb3534a7362c8ffa378c5dba
126	1	cheuyt	ˈʧeujt	adj	academic	1	t	vulgar	881f52b7752024d8e04012c8435286854d9d07e6
127	1	chewsi	ˈʧewsi	v	decide; judge	2	f	vulgar	8519827176f925095a742bdcb5d196f9a497a94e
128	1	cheyk	ʧejk	n	interior	1	f	vulgar	c831b3dcfb8288fb24c308bd81aca7170697fba5
129	1	cheykuyt	ˈʧejkujt	adj	internal	1	t	vulgar	64946e5813e80b9f7a0835770b126b721fc24d0f
130	1	cheylu	ˈʧejlu	n	wagon; carriage	2	f	vulgar	dbe47a1edf19cf9ef0aac7db0cb9155016aaccde
131	1	cheyt	ʧejt	n	skirt	1	f	vulgar	446ca5458b47634bbe32bc695229a1a7bdc5bf37
132	1	cheytatkhu	ʧejˈtatxu	n	title	1	f	vulgar	67f7302aa97b50ee85875749ff89b7fbf61d174c
133	1	chi	ʧi	conj	if; when	2	f	vulgar	70fe3abf316db28d74ae8568c0058f9a0489662b
134	1	chib	ʧib	conj	because	1	f	vulgar	d5c6d380e6a6a3e76a32f4f106427a7be172c701
135	1	chiba	ˈʧiba	n	flower	1	f	vulgar	3259ff9b5fa6331d30a9e4fd068573eaf930f7a4
136	1	chibalch	ˈʧibalʧ	n	florist	1	t	vulgar	17e4efa66a249904c3b59b5e2c9ec405df6e6cae
137	1	chich	ʧiʧ	n	petal	1	f	vulgar	e724a5d3af97cd5bd795b54568c2205125050838
138	1	chiche	ˈʧiʧe	n	screen	1	f	vulgar	46f7ee780d2611f3902248c6d3f9009152f9d6de
139	1	chid	ʧid	n	news	1	f	vulgar	1720f9ca0d4c845c13e01bdb120956248d3681bb
140	1	chidest	ˈʧidest	n	ray (of light)	1	f	vulgar	d7d3a6fda92d067d79825bd5db9367ffab190f45
141	1	chigch	ʧigʧ	n	experiment	1	f	vulgar	1bc3834325bf8c7b4e0c350cfd40c758d6ccf53b
142	1	chigets	ˈʧigeʦ	v	retire	1	f	vulgar	d3af68d1e55fe5e52339df6bca267a11cb62dae2
143	1	chigi	ˈʧigi	n	specimen	1	f	vulgar	ecc091441eea5541da62cc7d8b21fc078722e9e6
144	1	chihihkis	ʧiˈhihkis	n	infant	1	f	vulgar	58b87ee44c4c78c1b3253b58af2a6d5755c44c55
145	1	chihle	ˈʧihle	n	cherry	1	f	vulgar	7e8b4155e61e161ce868b30c2d4056d6468edd7e
146	1	chik	ʧik	n	right; entitlement; privilege; license	4	f	vulgar	1153ec8b10eeaa7988fa370887ae8d5be64177fe
147	1	chikh	ʧix	n	station (railroad; bus)	1	f	vulgar	0f4c95e1ceed283359d80a23a890040a9cba658f
148	1	chikha	ˈʧikha	n	shoe	1	f	vulgar	d9d7300dcfe0e0f4b8cdfab194855cdbf7855dbd
149	1	chikhi	ˈʧixi	n	mouse	1	f	vulgar	85dbd710e1ab3666b385dab64b9490309390c540
150	1	chiksengo	ʧikˈsengo	n	hip	1	f	vulgar	47d510a60065edb92aede9dd02b80a5aae605bc4
151	1	chiksu	ˈʧiksu	n	tiger	1	f	vulgar	b98c004a8d717d6b6a03ef39bc723946d6580bfe
152	1	chilb	ʧilb	v	agree	1	f	vulgar	0385f92a92c1a41755d2270aebda3acdbee67fb0
153	1	chilch	ʧilʧ	n	page	1	f	vulgar	44abdbe03f9418019dddb54ffe0c85bced50cc26
154	1	child	ʧild	n	ancestor; forefather	2	f	vulgar	319097d64bb9af7788e6efdb10e46e85c9b366f3
155	1	chilitn	ˈʧilitn	n	prostitute	1	f	vulgar	dd4794d168b946c44f7998e25a00a7efdebc6285
156	1	chilkh	ʧilx	n	question	1	f	vulgar	e9b8c792edd908d991dc80847a1192059c2f44e4
157	1	chill	ʧill	n	cream; milk	2	f	vulgar	f0bf4305880080b118963e9fbed01f6e3537fac8
158	1	chillakh	ˈʧillax	n	lake; pond; pool	3	f	vulgar	d834816649813ff07f32f3f2b5fbb9b6f3910382
159	1	chillakh al	ˈʧillax al	n	ocean	1	t	vulgar	958c7ad5dd60af9ffa57846644b2ff0a7785226c
160	1	chilp	ʧilp	n	nut	1	f	vulgar	f6dc417845b30726b5d232d16b74f54b0e002fc1
161	1	chilp ndisk	ʧilp ⁿdisk	n	coconut	1	t	vulgar	9d06b9a90ac7a387d980c1916151009ac83bfa8a
162	1	chils	ʧils	n	pin	1	f	vulgar	4d5d13081efc56e864e3adc8fc5e0e82a51c830a
163	1	chilt	ʧilt	prep	except; besides	2	f	vulgar	e8baa2ba4dd420e8f1fcd1aeded3f62f4148c695
164	1	chind	ʧiⁿd	num	three	1	f	vulgar	244a527139e5c6a3d1a24d57c61e9bd175fb1191
165	1	chine	ˈʧine	v	prepare; assemble; summon	3	f	vulgar	daf1ef942d4e8476c768056fe28b35fab7005ffc
166	1	ching	ʧiᵑg	n	insurgent; rebel	2	f	vulgar	454f1a5097f68ee41ad20bc1723a52379f47c478
167	1	chinhotsa	ʧinˈhoʦa	n	ring	1	f	vulgar	be7dc265884691a3c44efedf5ef7e2680d5367ab
168	1	chini	ˈʧini	v	surprise; startle	2	f	vulgar	af42cbc2422358a31038c249166165d7ba1fb6fb
169	1	chinpipkhol	ʧinˈpipxol	n	factor; variable	2	f	vulgar	a617121e78f5ac343eaf0a1f05d253b952831ed8
170	1	chins	ʧins	adj	serial	1	f	vulgar	ba2a38a69b84b4c9c884b089c65d132afcdf098f
171	1	chipech	ˈʧipeʧ	v	detain	1	f	vulgar	979c1c5147914fe3653236de62e58e99084e018e
172	1	chipechik	ʧiˈpeʧik	n	detention	1	t	vulgar	06c040b12c98360625fb8eaa22157333a11b7a7c
173	1	chipyu	ˈʧipju	n	road; street; trail; artery	4	f	vulgar	7a2b4b68870df353104ffecd452ef55bf5783367
174	1	chisk	ʧisk	n	guy	1	f	vulgar	7a64bdb2f981f73361431c52a10ebc7b693828a6
175	1	chist	ʧist	n	bass	1	f	vulgar	145b9a49f6a35b0d9dd08d6e92d6a6bd42aaa07d
176	1	chitdol	ˈʧitdol	n	adventure	1	f	vulgar	9774d1efb4dda9d2203b32c1dc2b7a38b081de7e
177	1	chitn	ʧitn	n	man	1	f	vulgar	0b050370ec27c25707d0edb594c609e9f369d1ab
178	1	chits	ʧiʦ	n	flesh	1	f	vulgar	89b3e37fb57ae333ca684805d9debc32e8e2f1f6
179	1	chiwe	ˈʧiwe	n	blanket; quilt; sheet	3	f	vulgar	36959674daf18b157b6099ef9ae178571c63b448
180	1	cho	ʧo	v	think; consider; analyze; ponder; meditate; inspect; scrutinize; examine; audit; probe	10	f	vulgar	6b12f4b6e7edac04316550aa047189056dcaa823
181	1	chob	ʧob	n	resident	1	f	vulgar	7b378f06e0ba39377b97322b7345b04b9ea48175
182	1	chobe	ˈʧobe	n	courier	1	f	vulgar	902549a76cbf3bff3b57a799e7bfb87554c9dcca
183	1	choblo	ˈʧoblo	n	nail	1	f	vulgar	604081888d53373472d3f8ce9910e2bc49b2b6a3
184	1	chobn	ʧobn	adj	intimate	1	f	vulgar	db06932eceb0592e55fbc41c6085b5682cc5ffa6
185	1	choch	ʧoʧ	n	year	1	f	vulgar	e26b30b400fadba21425683aaab2b7ca589a3a45
186	1	choch hol	ʧoʧ hol	n	decade	1	t	vulgar	e9b368562e8b39ba99a617aba29da05210e43a62
187	1	chochne	ˈʧoʧne	v	hiss	1	f	vulgar	bc5545abe1f5f27cad66e5624658c813dd9e225d
188	1	chochto	ˈʧoʧto	n	shark	1	f	vulgar	440a7323c3606bd8309bf2a35e7ae70926bb7dbb
189	1	chodn	ʧodn	n	oxygen	1	f	vulgar	c6716a2824d5173af7e9f4036292a428c9c04e68
190	1	chodu	ˈʧodu	v	shuffle; shift	2	f	vulgar	43155b35dd0b0c3d8ff87bf7579eddc4ef765f26
191	1	chohegch	ˈʧohegʧ	n	pet	1	f	vulgar	1fcb130ff705929cbd9b108e73258a6e14377a2b
192	1	chok	ʧok	n	drug; medicine	2	f	vulgar	689f24b93e10b46c924a56b8073bc0fb3f8e4b18
193	1	chokhgi	ˈʧoxgi	adj	rough; raw	2	f	vulgar	ec4bd4249b9fd20058c694d97d45927cae8e43f1
194	1	chokho	ˈʧoxo	det	few	1	f	vulgar	597b4c0aed2a86ade87a105749ce4fcb58e104f3
195	1	choknilkis	ʧokˈnilkis	n	theory	1	f	vulgar	1f52b6c7623135eceee2765617777fdf05c23685
196	1	chokuk	ˈʧokuk	n	drugstore	1	t	vulgar	51e3d49527e02a3766fb87a195f84ed819fd66a2
197	1	chol	ʧol	adj	necessary	1	f	vulgar	04d3896e350a0389a11cd76b682ce59d15cedb37
198	1	cholkh	ʧolx	n	vagina	1	f	vulgar	92212ca6770ca49bc43e0b41beebc28d726731f8
199	1	cholp	ʧolp	n	wolf	1	f	vulgar	066c72885c706cc90a20d552201c897015e5c07d
200	1	chols	ʧols	adj	fertile	1	f	vulgar	162f3afb6cc3db0a60d54a3284d67cf95a99aaaa
201	1	choltsa	ˈʧolʦa	v	fascinate	1	f	vulgar	93aa99c97e3bbec170704eeac2dd56fde0c46f33
202	1	chondu	ˈʧoⁿdu	v	refuse	1	f	vulgar	2729ddca16a77e6976f9c6c46866afa1fbf16058
203	1	chonelbi	ʧoˈnelbi	v	perform; behave	2	f	vulgar	49833d19f88f2466ea4213dba6f964d04ec2c8a0
204	1	chonw	ʧonw	adj	thin (narrow)	1	f	vulgar	fdd05438b405a0a5f30ea16e29dbd1c32d1b0c59
205	1	chopa	ˈʧopa	v	control	1	f	vulgar	7ecb83888323e17c46f3e9a5fa6e48b522f5aa95
206	1	chos	ʧos	n	spot	1	f	vulgar	092c22a089eda3e1fdedb158d9e2bc70ef7e179b
207	1	chotn	ʧotn	n	ferry	1	f	vulgar	57b8a12ea1873783159ea1a9928ca1a669f6bfe4
208	1	chotog	ˈʧotog	n	log	1	f	vulgar	b38aff50e48e80872911b63c1ed6b5c5c62dbb6f
209	1	chowku	ˈʧowku	n	level (degree; stage)	1	f	vulgar	72d2413a8096d78bc1bf72d46d7d8f3c6a711a8f
210	1	chows	ʧows	n	fantasy	1	f	vulgar	bcb145d2b2cfdd8a0d2b34870917e1bd1c56386a
211	1	chowts	ʧowʦ	n	asteroid; comet	2	f	vulgar	c27d902e5b16ecba8875ce5675d18737664d722b
212	1	choyk	ʧojk	n	glove	1	f	vulgar	19efaffde84ab37c645ccec6ce8424da67abcf22
213	1	chu	ʧu	prep	at	1	f	vulgar	da254a54f1be10d60cf85185899744c45a9d3ea0
214	1	chub	ʧub	v	confuse; distract; complicate	3	f	vulgar	af228a539f31b4ca461ac7753811d044d93d5e53
215	1	chubal	ˈʧubal	n	gallery (art)	1	f	vulgar	79b7778b002b75e5a3cceb51610f3a26a013e41e
216	1	chubilp	ˈʧubilp	adj	complex	1	t	vulgar	ce271c2d5f78f9107c3ac2b55c712d56a1afc02a
217	1	chugch	ʧugʧ	v	mean (signify)	1	f	vulgar	245662ece007d294bd0667ba70f72a9da6b7de90
218	1	chuhing	ˈʧuhiᵑg	n	silence	1	f	vulgar	cf0f9dc6e2710a9a18ff6920daf690ffee2a3fbe
219	1	chuing	ˈʧuiᵑg	n	mistake; error	2	f	vulgar	80bf9f43f4fb9f94632f2723a301e4511bd034ec
220	1	chuk	ʧuk	v	trip; stumble; slip	3	f	vulgar	f6b4f21a1ea944eb178987d97fbe2e531b1f3373
221	1	chukh	ʧux	n	trial	1	f	vulgar	dbffc6e821e6a78ef755b02ab2c55d9996b40dfe
222	1	chukill	ˈʧukill	v	intimidate	1	f	vulgar	4e8030d1717716e0ef9482ebf33469a4a1097d33
223	1	chul	ʧul	adj	long	1	f	vulgar	f31319547bc773081e563252a4a9e2bc7302ee04
224	1	chull	ʧull	n	tie	1	f	vulgar	b2711517393b6cee0342db5dfd59ae9e56b37da3
225	1	chult	ʧult	n	summer	1	f	vulgar	451b8b244e5d9ed808193ba3206ab807d3e35175
226	1	chumb	ʧuᵐb	n	size; capacity	2	f	vulgar	5cc8cf41c66ff9f3e55920b2ca813eb7e19f13ab
227	1	chumbu	ˈʧuᵐbu	n	outline	1	f	vulgar	b1c2e24111486f2e7b250babd1a94b7a4ec4b1d3
228	1	chunchi	ˈʧunʧi	adj	special	1	f	vulgar	c7741afac01b8cc55c81e8f3042a32bc422c2c66
229	1	chunchisk	ˈʧunʧisk	adv	especially	1	t	vulgar	c4eb236fea53956f7594af5e915cb85fa74fa2ed
230	1	chund	ʧuⁿd	adj	hot (attractive)	1	t	vulgar	b579f2d2d1f74288d3acfc5da262aee89182ead0
231	1	chunda	ˈʧunda	v	impress	1	f	vulgar	5738e3eaf05017674a3540f0b6cc93ae76333dce
232	1	chupkhu	ˈʧupxu	v	call (refer to by name)	1	f	vulgar	bbd7b6299a10d34f37197357af689f1d988cded0
233	1	chus	ʧus	n	destination	1	f	vulgar	e25bf90c40571be680e689528680afa777422633
234	1	chust	ʧust	n	urge	1	f	vulgar	539aede5a1880b68ace7e898441bc08fbc30756d
235	1	chuswe	ˈʧuswe	v	freeze	1	f	vulgar	8d65d1b9fe9cd091dea5402ea5a549f6f6b606b0
236	1	chuswek	ˈʧuswek	n	frost	1	t	vulgar	dd7da6075db919bdd09f3e110179c8e260e5e6f1
237	1	chutba	ˈʧutba	v	harass; intimidate	2	f	vulgar	453d7fc729f27c835c7cdea5ea0daf87100b474f
238	1	chutchutn	ˈʧutʧutn	n	perfume	1	f	vulgar	9ec271abbc0f846a14fad89c612779c1b7badf90
239	1	chuttuld	ˈʧuttuld	n	artillery	1	f	vulgar	db9763daea31c1e0dd1ef9facaa0a7df8e16fbc1
240	1	chuygu	ˈʧujgu	v	migrate	1	f	vulgar	897d48c1bba7777ae0928103f63143a37130289c
241	1	chuyl	ʧujl	n	career	1	f	vulgar	06cad16ae3112fa5e67661162f8c2907907144cf
242	1	chuyni	ˈʧujni	n	sauce	1	f	vulgar	e55d2aae243b2d2a9367008982d3af89843b0077
243	1	e	e	pron	something	1	f	vulgar	6aab15ab2979dcaab9052504fd84cf605b9aada0
244	1	ebn	ebn	v	receive; collect	2	f	vulgar	fe9257a6578d8cdbd263ebb4154bae82088e1dfd
245	1	ebso	ˈebso	n	wax	1	f	vulgar	df7855b160243a8cc220b710a00506981690e2d9
246	1	ech	eʧ	v	talk; speak; pronounce	3	f	vulgar	b4c764489a8541952ab35ceb8505e38810dd2a97
247	1	edyilkh	ˈedjilx	v	roll; revolve; rotate; spin	4	f	vulgar	302847e24b15771f3de99843ce0e746449e884c6
248	1	eg	eg	adv	here	1	f	vulgar	3ece9f03df69564e55b14b5a7df50c318c882ed2
249	1	egullets	eˈgulleʦ	adj	deaf	1	f	vulgar	d0c9505d4fb728bbc25fbfe9da3d5469c25da177
250	1	ehe	ˈehe	n	step (footstep)	1	f	vulgar	f0e072350f8545af07b90d6a7a99c1d0a46afc05
251	1	eho	ˈeho	v	register; book	2	f	vulgar	14091134ab6651bd867876e38703e2cc15de3050
252	1	ehold	ˈehold	n	vein	1	f	vulgar	8e8014ec50feafa8b89af6f698cd011f5f710476
253	1	ek	ek	n	queen	1	f	vulgar	b73bec5f6de4e86921757f927a6758e1e86f69db
254	1	ekh	ex	n	silk; thread	2	f	vulgar	50fdf1500f794dfc339d9e92d759ba94d443769e
255	1	ekhkayt	ˈexkajt	n	stamp	1	f	vulgar	e15130a0584bd9fd9164049186bc85a313066fce
256	1	el	el	n	worker; employee	2	f	vulgar	c12da53addd8441c237eea92db6616163c60514a
257	1	elch	elʧ	v	manufacture	1	f	vulgar	49ce5f1e53fb0df6890056f97d42a8d22c23868d
258	1	eld	eld	n	complex	1	f	vulgar	d43f813fb88fb74b89b68109af1e321fc2ed3b0d
259	1	elik	ˈelik	n	visit	1	f	vulgar	dabb2e4721be82d63f07267e862ed2646d68ff79
260	1	ell	ell	n	empire	1	f	vulgar	17840fa46ab49eee7e8443872036a43f654d9ffa
261	1	elli	ˈelli	v	glow; sweat	2	f	vulgar	3ac67bd728cf5501abd7b934bf22c17bd5def35c
262	1	elp	elp	v	sort; arrange	2	f	vulgar	56ea3caca6397453fa7ee92b5a87eecf609ad84b
263	1	els	els	v	steal; kidnap; rob; snatch	4	f	vulgar	d725a5a83923c8d442c105644454fa607d2f87c7
264	1	elt	elt	adj	happy	1	f	vulgar	17d9c08eb828db32eb921b7941fcf415e3ed5565
265	1	elts	elʦ	v	might	1	f	vulgar	13b8e71d42b8edaaab8d6cb1b3eadedd0de09fb7
266	1	emb	eᵐb	n	peace	1	f	vulgar	684a031a04ccdc76caae3ec7e29fb6a5545bdf2c
267	1	embu	ˈeᵐbu	n	basket	1	f	vulgar	c58940959b3bb27ca84639b6af47569c9e657be0
268	1	eneto	eˈneto	v	escape; flee; dodge	3	f	vulgar	2705ad13ed805cf9285434fd1a25a1ceeed66db0
269	1	eng	eᵑg	n	bag; luggage; baggage; equipment	4	f	vulgar	09f9adf23b187b89ceb458cb00eeb3f0cdf1a8c7
270	1	eng	eᵑg	pron	you all	1	f	vulgar	0c316392f323bd06a43b3e4c0b6ee4863423c90b
271	1	eng yalb	eᵑg jalb	n	backpack	1	t	vulgar	9400fbb4b89f6d146ae201d34c347226acccc2ee
272	1	engu	ˈeᵑgu	n	letter (of an alphabet)	1	f	vulgar	da10de39a4e4923e9438906a0a09c597b4ac9c05
273	1	engulkh	ˈeᵑgulx	n	accountant	1	f	vulgar	b3de64124fe7c6a7fb979d05218056074e727f25
274	1	enkh	enx	n	chapter	1	f	vulgar	84a31ef5629b5240ca59da0e1dcae0b11f76a206
275	1	enwopkholp	eˈnwopxolp	n	upper class	1	f	vulgar	df08bfd09aad78a419bcbe15947bfba2efeb490f
276	1	epkeyl	ˈepkejl	v	use; utilize; manipulate; exert	4	f	vulgar	6980f7b837d1aff5d761742ecd731d9c09b5a6c4
277	1	epkeyl	ˈepkejl	n	use	1	t	vulgar	73dcb6faa5055765be4c2b8be7fe969da6000f2e
278	1	epkudn	ˈepkudn	v	warn; alert	2	f	vulgar	610aa45aac4d2861b204f42dfbffb5ace5c33deb
279	1	epye	ˈepje	v	get; obtain; take; acquire	4	f	vulgar	7e32caf74e924cdc9e9d33a09dc065bc989eaeeb
280	1	es	es	n	beverage	1	f	vulgar	414999c0a7b9f615d55ca3c2bb55ae20ecb3e884
281	1	esk	esk	adj	yellow; orange; brown	3	f	vulgar	9f9ab8fab0d2e113d0824e94efb0a0de7b88b20f
282	1	etn	etn	v	swallow	1	f	vulgar	e786d6472f220c586ef77a3020e719478fd86b2a
283	1	etnelkh	ˈetnelx	adj	vibrant	1	f	vulgar	e1e6146bee5a05ee93fa8d46072a8c1c7c170043
284	1	ewch	ewʧ	n	note	1	f	vulgar	293ffc686bdada5c478e22fd062cdfb57ca10f28
285	1	ews	ews	n	front; facade	2	f	vulgar	d18195487eba8bfdf9139fd5278b049a8d2348e5
286	1	ewts	ewʦ	v	stamp; press	2	f	vulgar	6e383606e542cd1b7e017fc7e2511c108054c521
287	1	eygi	ˈejgi	v	burst; explode; blow up; blast	4	f	vulgar	ddfb932c94f29035410635dee86172342a5d99f2
288	1	eyiws	ˈejiws	n	trouble	1	f	vulgar	8bea67599bf6d0bf4bb5145a620fa5dba4548cd4
289	1	eyk	ejk	num	one	1	f	vulgar	a3f0a88caaec4ecee853f11f8d78356ecc0c10e4
290	1	eyl	ejl	n	census	1	f	vulgar	c6a94cd091d3aa8c526a9dc560982146b8f1a65a
291	1	eyt	ejt	n	grandmother	1	f	vulgar	4fe74263f9636330ee4c30ed475704c70818eb52
292	1	ga	ga	adv	much	1	f	vulgar	52b2676c07a5298c7bb14cdaa87a5c06ea545951
293	1	gabbo	ˈgabbo	n	yogurt	1	f	vulgar	0a6ffd2a6509838603ad143cf07c7698381e0a67
294	1	gabows	ˈgabows	n	pottery	1	f	vulgar	83c310c5a3748b72d7cc7f86f9b52d4b62db091b
295	1	gach	gaʧ	n	waist	1	f	vulgar	53a96fafebed4874ee5ef21011cee39c6ca4ea2b
296	1	gachtest	ˈgaʧtest	n	tea	1	f	vulgar	08d48d4632a36563126f080131558a310b60cca9
297	1	gagch	gagʧ	n	corn	1	f	vulgar	6b4b5e8e4457340aa09692503c0491f040bb9be7
298	1	gak	gak	n	guide	1	f	vulgar	32962fc640e125c530421089a94bade8ff7cd6de
299	1	gakatna	gaˈkatna	n	chemical	1	f	vulgar	7f31d9eba98233bc93ba37caadb01c1c3d5b7d82
300	1	gakhku	ˈgaxku	v	drink	1	f	vulgar	184159ffacdca9aa36f3c1c03283c6affdf1bbd1
301	1	gakhku	ˈgaxku	n	drink	1	t	vulgar	4ed7a070154f23f2844321170f110ce6e1fa91d9
302	1	gal	gal	n	ambition	1	f	vulgar	82bf321726827e192d30574a1fccd3b496b7ad71
303	1	galbi	ˈgalbi	n	stump; root; source	3	f	vulgar	d73b13a5957f881aa005e486e1caae83b1a695d6
304	1	gald	gald	prep	beyond	1	f	vulgar	b3b55a8ed42bd3c65c4ed5552e29b61359d037cd
305	1	galli	ˈgalli	adj	dumb (speechless)	1	f	vulgar	8f348f0e65b5b669875d8184bb9e768447611e0f
306	1	gallo	ˈgallo	n	section; piece; portion	3	f	vulgar	e4d2eb0838b82e69bfc875b92833c4820a820550
307	1	galt	galt	v	grow up; sprout	2	f	vulgar	a2de526c0e7588a3544bcd357eb5bf5f7089f277
308	1	galtso	ˈgalʦo	n	coil	1	f	vulgar	9fa04f6c483a0616b8a484232e3ef2998f8813f4
309	1	gamb	gaᵐb	v	shine; glare	2	f	vulgar	34f8946e08aa2c231b8088bd5092a1c390968338
310	1	gambi	ˈgaᵐbi	adj	shiny	1	t	vulgar	b93a4cc53d34845d402ce704f12023b84b1cd1f3
311	1	gancho	ˈganʧo	n	shooting star	1	f	vulgar	1f8bcfbda7a47bc853bb7c480716cd1684f25935
312	1	gane	ˈgane	n	beetle	1	f	vulgar	0d46c70b1b14d7c4f3145610837c6c04901fdcf8
313	1	gankh	ganx	n	princess	1	f	vulgar	04258dd82492e78be6e0fc2e30b55cf9b9e5babd
314	1	gans	gans	adj	infinite	1	f	vulgar	c03adc2c7f5e298db1291b915e182ecb559718c8
315	1	gapkhondu	gapˈxondu	adj	exact; precise; definite	3	f	vulgar	4b567ed0a0c74dce9260d0806a2709efb7597b5c
316	1	gapkhondusk	gapˈxondusk	adv	exactly	1	t	vulgar	3c8d8a90b7254072952609bc92359455b5582bc4
317	1	gask	gask	n	chalk	1	f	vulgar	e00c499cfc8dcde3b01278a286023e176d439b10
318	1	gassimb	ˈgassiᵐb	adj	right (direction)	1	f	vulgar	a370f1cc82a21244dff9c1fefd93352ab4e13ec9
319	1	gatn	gatn	n	shield	1	f	vulgar	be01f13ce674a5bb54ecc6e06e7a9119850710ee
320	1	gats	gaʦ	n	beard	1	f	vulgar	1d70cf4a43cd1d2eeeb5df530ab145da3c186d37
321	1	gaws	gaws	n	compass	1	f	vulgar	3433180cf384b4448d1d305a189f3c911bff65a4
322	1	gayl	gajl	v	decay	1	f	vulgar	559c933dbc75cfc20575965aa2e1851380070825
323	1	gayuts	ˈgajuʦ	v	follow	1	f	vulgar	47e5005b24d958811071b94ecb63a27d81c618e2
324	1	ge	ge	conj	or; either	2	f	vulgar	affd0dcaeeb35aca2aad10fb7bcc6eb312e56903
325	1	gebo	ˈgebo	n	habitat	1	f	vulgar	c87ddce1eea55898616f8b0d5b4c5b2a20103d7e
326	1	gech	geʧ	n	brick	1	f	vulgar	51afcad3eb9568447641c00cba6cb1260309b5c7
327	1	gegch	gegʧ	v	see; understand; realize; look; read; perceive; envision; foresee; examine; peer; study; anticipate; predict; squint	14	f	vulgar	ab7f6ae6da320b6fd154ffba1775e0a75340f5cb
328	1	gek	gek	n	remains; remnant	2	f	vulgar	619b5393a3924cceaa7b982f1b7b71d63583d6c9
329	1	gekni	ˈgekni	v	export	1	f	vulgar	1868dfee5eb59ee5d864f47b5b75e34f99bad331
330	1	gelkh	gelx	v	change; vary	2	f	vulgar	3d69cc8209f843c6191967bff61bcd83463dc30a
331	1	gelkh	gelx	n	change	1	t	vulgar	b52f9eef5a100a08a7e3eaf174c533810c6d71fb
332	1	gelko	ˈgelko	n	chart; graph; diagram	3	f	vulgar	cb0e67d0333ce387f5a801edcaae30a517ca3161
333	1	gellel	ˈgellel	n	plateau	1	f	vulgar	deac2770ff585b7fecfd01dee67f7f7c4b998b10
334	1	genbe	ˈgenbe	n	intestine	1	f	vulgar	3c8f8f5a99258b47689af28898906e2c860f766c
335	1	gend	geⁿd	n	interest (curiosity; concern)	1	f	vulgar	a7669846bef33cbe6e767893313fbefcae5d4a65
336	1	gendeb	ˈgendeb	v	torture	1	f	vulgar	85065ce16c63e052a72cfa1a0bf9f533a9cb3edd
337	1	geng	geᵑg	n	anxiety	1	f	vulgar	8f13e74bf85f5395925dc161cb9a1e880cf838b8
338	1	geptebi	gepˈtebi	n	uncle	1	f	vulgar	0a5114e74c36c2bd2d07e1c403c6961fb743384b
339	1	gewch	gewʧ	n	stool (seat)	1	f	vulgar	d99dcf964d46d53b2d55e19f5d0f7543d315dca0
340	1	gewsi	ˈgewsi	v	raise; erect	2	f	vulgar	f3c6bea64c78db4acd14b1506f2c0a024b5523f3
341	1	gewts	gewʦ	n	critique	1	f	vulgar	546ea8d3a44a126308f9dd7ae9991cf9b5e9e13f
342	1	gewtsots	ˈgewʦoʦ	v	criticize	1	t	vulgar	0e685bcb89629082e92d10661adf5ae431176e08
343	1	gewtsotsi	gewˈʦoʦi	adj	critical	1	t	vulgar	ac3e60a279214f15655ffd9ff1637a3b206c8813
344	1	geyk	gejk	adj	triple	1	f	vulgar	31477fcf486f70ecc7d18a96b69e4b89e623d0d3
345	1	geyoltsa	geˈjolʦa	v	charge	1	f	vulgar	ac5596a837e11fd3d2a837021a32ea914bc27168
346	1	geyto	ˈgejto	n	wife	1	f	vulgar	3c7637986211cfc8b1e0d6d50833a5ed22b71f13
347	1	gi	gi	n	home	1	f	vulgar	aacea610c40c9d9fa7407eb2e1caa0d5eb4d0b90
348	1	gib	gib	n	saw	1	f	vulgar	5c340b26315de5cbd4dae368dc6cb35e8bf3830f
349	1	gigch	gigʧ	adj	stupid; dumb; dull; silly; dim; blunt	6	f	vulgar	1a97e12d6577d29069894489ddbeba20f2a8bffd
350	1	gigitta	giˈgitta	n	core	1	f	vulgar	c391aea0cebbfee39d4ca62376c0e00c533073ca
351	1	gihang	ˈgihaᵑg	v	grind; chew	2	f	vulgar	408140dd3a5b9430f4669ea89d4a9972334025cc
352	1	gihubins	giˈhubins	n	dictionary	1	f	vulgar	461f6eddf5908cd36865f6fb42a28f4a4ee3e444
353	1	gik	gik	n	sorrow	1	f	vulgar	26b09e91dd9bd00e23061ea9abee2e947a7b7541
354	1	gikhok	ˈgixok	v	relax; relieve	2	f	vulgar	b66105826d5587c02ba7d96334e00e98a544dd72
355	1	gikilb	ˈgikilb	v	approach	1	f	vulgar	d774012744ffc5a48606f9fbbe805e43ed84cc2e
356	1	gild	gild	v	recite	1	f	vulgar	0ba51791f02a403c62dc8ccc9280e9487f2a57a0
357	1	gilemb	ˈgileᵐb	n	literature; prose	2	f	vulgar	f910c0825a50b25b37b8c10bfa62f76525ee7064
358	1	gilhach	ˈgilhaʧ	v	fix; mend; repair; recover	4	f	vulgar	326cacb9fc491bb6f62459f268b8a455ecb137b4
359	1	gilkh	gilx	v	lift; climb; boost; escalate	4	f	vulgar	f315f0fe1ef913e88253f4259c3f8855bb392ab6
360	1	gils	gils	adj	mobile; portable	2	f	vulgar	ed5876954a6c782029f0efd8c8798730d8c4ea98
361	1	gilt	gilt	adj	sophisticated; intricate	2	f	vulgar	5a3fcfbca5322a9c1273cd031065818f10aa2fb4
362	1	gilts	gilʦ	n	thumb	1	f	vulgar	c2c30136f8c1b7cdcd818819e8adb4c4f6eec339
363	1	gind	giⁿd	n	flaw; defect	2	f	vulgar	ffd2626c76e8a66a5d9bdbd0705e431898be4e54
364	1	ging	giᵑg	n	biscuit	1	f	vulgar	966fb94d0e1a8ca8c3b3018d255e7bc102413b95
365	1	ginw	ginw	n	revenge	1	f	vulgar	f12db279cccb5f45c09ac228f05d7f9bb81c8bab
366	1	gipta	ˈgipta	v	inhibit	1	f	vulgar	0b50cb9e54c2ef2751255811d1a4fa216f0bd6e3
367	1	gis	gis	v	cast; fling	2	f	vulgar	cff8a8eae28d6b6b7f00de2e988b6eaabc99ab00
368	1	gisk	gisk	n	dinner	1	f	vulgar	8afd7c88d1c25e4698de6390f07f1b1eedc2e095
369	1	gisse	ˈgisse	v	please	1	f	vulgar	29c712d8108ddcb2b8625a7e7556c6c097e273d9
370	1	gitbok	ˈgitbok	v	celebrate	1	f	vulgar	2f9d8ecf0b7e553f49f1a829b4deb13292930259
371	1	gitest	ˈgitest	v	ignite	1	f	vulgar	aba9c827ab9f121a9277a1f880c54a7856f6cf73
372	1	gitkha	ˈgitxa	n	priest	1	f	vulgar	27a6e1bc29c286e9168ba7d5fd6fa68cbdaa3e07
373	1	gitkhach	ˈgitxaʧ	n	farm	1	f	vulgar	2c0dcf42bc3ab5565c486f04386eb9d03888bf80
374	1	gitkhachulch	gitˈxaʧulʧ	n	farmer	1	t	vulgar	9a4664ab7d79eb4fd27f51e5ed07add7022eb769
375	1	giwch	giwʧ	n	foam	1	f	vulgar	0db8c2de29dbfeb1110baa15802123ccf10ca208
376	1	giws	giws	n	justice	1	f	vulgar	5b7bea53c32d534a66e51dada8186e7a9a87a3f9
377	1	giwts	giwʦ	n	spectrum	1	f	vulgar	bf70de827d62faa81e74e642bdae953e256c341b
378	1	go	go	adj	good; excellent; fantastic; wonderful; fabulous; terrific; superb; hot (attractive); nice; great (excellent); moral; warm; amazing	13	f	vulgar	f48a25c21fff06f981daeaeb2fd952392e395fd7
379	1	gob	gob	adj	smart; intelligent; clever; wise	4	f	vulgar	24d48d44eb179c684eab37f73e99bc2f4674a7ba
380	1	gobn	gobn	n	map; layout; diagram	3	f	vulgar	5e5a9db65b476ffd2fc2535cd9ee24c29064605c
381	1	gobo	ˈgobo	n	cuff	1	f	vulgar	6b807530e8a4521ab132dc6ad3888de9909d26fa
382	1	goch	goʧ	v	glide; slide; slip	3	f	vulgar	2753afb646051129b26b3a3e8248203facd929e5
383	1	gochnu	ˈgoʧnu	n	orgasm	1	f	vulgar	358abef42a448fa0c43b406ddbaf63eab061daee
384	1	godobn	ˈgodobn	adj	stable; steady; consistent; compatible	4	f	vulgar	0b39cb6eba5217a1c92e5000bff77ed4a27044b7
385	1	gohi	ˈgohi	pron	one	1	f	vulgar	c96ef0282e2a69ae598bc6c28707b108bf10fc17
386	1	gohu	ˈgohu	n	custom; tradition	2	f	vulgar	a6fd0669c02fd66b7b6ebffa8226cdc3145da2fd
387	1	goittu	goˈittu	v	multiply	1	f	vulgar	7c173cf4b7d934de2923dd202b67ac992dc66d92
388	1	gok	gok	v	seem; appear; imply	3	f	vulgar	dbcc00eefa587d2216892061236fdbccd2e5366a
389	1	gokhsi	ˈgoxsi	v	enrich	1	f	vulgar	7cdf33b3984e762e98af032ef0b7b9eb579d58c2
390	1	gol	gol	n	comb	1	f	vulgar	8b8f45815b63f30d4ec4cd51169cf67ad8a92090
391	1	golb	golb	adj	fluent	1	f	vulgar	ec20072eb5412bef1b4d8fd53095d8097efc9313
392	1	golch	golʧ	n	meat; fish	2	f	vulgar	937e44183d7029948791d0bdb6458efae1b09dc7
393	1	golchel	ˈgolʧel	adv	else; otherwise	2	f	vulgar	5d1c6f9977b686192903bc8e790f7f0d8cea2843
394	1	gold	gold	n	mustache	1	f	vulgar	f8e811babb6e17d5205b5eb22417a29b54dccb03
395	1	golkh	golx	n	whip	1	f	vulgar	e949f8ed6a8dcb7db9ed65faf805d9c1b07972da
396	1	golp	golp	v	operate; perform; treat	3	f	vulgar	042052abe8e034f22c9fa905489eff15793cc9ca
397	1	gols	gols	n	bunch; array	2	f	vulgar	b7fd1fd89a985a32520051836eef562ceafe9f36
398	1	golt	golt	adj	hard; difficult; firm	3	f	vulgar	4ca8964a50ffe0f891a2618c8905b05e78b3d6f5
399	1	gomb	goᵐb	v	drain	1	f	vulgar	37848d8f9386b0f8a1f492797eae50fe44f6ec3d
400	1	gombik	ˈgoᵐbik	n	sewer	1	t	vulgar	1faabe19065f2fec5b613bd340b284fba6aeae32
401	1	gong	goᵑg	n	alphabet	1	f	vulgar	49bc1683bf030d7bf17a688851c1a99c4bd86415
402	1	gonkh	gonx	adj	noble	1	f	vulgar	f41118427cdf65795958920dfb2df8639c1f1471
403	1	gonno	ˈgonno	v	reveal	1	f	vulgar	6a10045b31f7df6395c1501f925329c21df7ae8f
404	1	gons	gons	n	oval	1	f	vulgar	47ad6f859f537ec75d5b0cb29d6ec5b674f56f7b
405	1	gonyolkh	ˈgonjolx	interj	no	1	f	vulgar	4f627521eef94c6ed4f3daabf4ae247830fa75e3
406	1	gopo	ˈgopo	v	mix	1	f	vulgar	d641e5cd005d8d80637c51cbcc217ce2e84c295a
407	1	gos	gos	n	soup; broth	2	f	vulgar	ce6b408dc465a497a8e6b17024f79f4a43318cb2
408	1	gotn	gotn	n	room (space); capacity	2	f	vulgar	dc3d7f08a08f80e5877f707587b5a9f898e47f37
409	1	gotni	ˈgotni	v	forge	1	f	vulgar	53882c005d80f21abbe7607efa06ad0e873390c2
410	1	gotusk	ˈgotusk	n	bump	1	f	vulgar	930b1438e59be947e0e23f587bd6d72d44a374b1
411	1	goyl	gojl	v	jump; leap	2	f	vulgar	f7965d4522b67f02816f16fbecc8c3db08cc14fd
412	1	gu	gu	adj	real; authentic	2	f	vulgar	0c72a5069622289ad6e385ba02a61827f2c6afc3
413	1	guch	guʧ	n	bow (decorative material)	1	f	vulgar	8e78a0f156f615d278c31c0156bdc1ae926b2ce1
414	1	guchi	ˈguʧi	n	spasm; seizure	2	f	vulgar	5801d34b8d6cff26db1e8edcea24c487ad06661f
415	1	guchu	ˈguʧu	n	patent	1	f	vulgar	8af5e8211e15929dcc6d554dde155295ff8c7f03
416	1	gudn	gudn	adj	clean; clear	2	f	vulgar	5f2ce177ff585689d1bbacf88ab9ee678d85db6a
417	1	gudn	gudn	v	clean	1	t	vulgar	29ea3728c131fa8e41315c8f53520db2efe02afd
418	1	gug	gug	n	parent	1	f	vulgar	bf2a4aad7ab9c1a7d0f1529d61bf0f6a6c9ad4db
419	1	gugo	ˈgugo	n	dot	1	f	vulgar	76d7c8f8ed527d6e72875d0a8f4afc743b9a34b8
420	1	guk	guk	v	spill	1	f	vulgar	de5c270424d083e80a42720a5cd1a67cb6f95dde
421	1	gul	gul	adj	coherent	1	f	vulgar	63a68fd1fc664e6039631b475fe285ec1d8f938f
422	1	gulch	gulʧ	n	race (competition)	1	f	vulgar	fad4b2a8ed03b6fe24ea7bc58b261b348e2793d0
423	1	gulits	ˈguliʦ	n	twin	1	f	vulgar	68f49a8707a33e5fd872a35fbc3488749545611f
424	1	gulp	gulp	n	mill; laboratory	2	f	vulgar	629a88d48dd2e86b892d64e4b9c2727eba1113e4
425	1	gult	gult	adj	complicated	1	f	vulgar	3a75902b24ea4d92a7fefe00627fa56c03faf8a3
426	1	gunkh	gunx	v	volunteer; enlist	2	f	vulgar	4a01ea455719ab81dfd1b6a8ac1f0dd4e62e11a1
427	1	guns	guns	n	wind	1	f	vulgar	7eef1afcd7a146ee496f49c20b675113a9944b2c
428	1	gupkiwpo	gupˈkiwpo	n	ankle	1	f	vulgar	2b3fe218af173f56095720749c63fbfd770eaeed
429	1	gus	gus	v	solve; figure out; deduce; deem	4	f	vulgar	6d7792d3e4c1a788e8cdf47e2bed9b2dd371fc00
430	1	gust	gust	n	dress; costume	2	f	vulgar	14aa4954c2532cc113f2bbaf94a5cc208889d06b
431	1	guswu	ˈguswu	adj	external	1	f	vulgar	dd47788dbb51c58838b0a6c961064133334d8449
432	1	gutn	gutn	v	blush	1	f	vulgar	6815f85754ab72415a165c0567ff927432365547
433	1	ha	ha	det	all	1	f	vulgar	d4a0f55f27eba221986530371499830b499ccc4b
434	1	hab	hab	interj	hello	1	f	vulgar	c433d8369ccb57fa86741ac67246e7a6a8ac6ea1
435	1	habe	ˈhabe	v	deal	1	f	vulgar	b8847f9db4ed003a499c7855799bc5d8ac5f6547
436	1	habelch	ˈhabelʧ	n	dealer	1	t	vulgar	721271decb5d5ef49206d96f6964ac29883a8dd0
437	1	hach	haʧ	v	find; discover; detect; encounter; uncover	5	f	vulgar	698c6cf912054d5de1c370e47e29facd04bc6614
438	1	had	had	n	lawn	1	f	vulgar	03368e2be5f37368fa313580f0c5005649ae4ddb
439	1	hadyotn	ˈhadjotn	adj	rigorous	1	f	vulgar	6730aa00462e8fdcaeeb9e8b338871737c0613e0
440	1	hag	hag	v	notify; inform	2	f	vulgar	013998c67c3f74a3dc7dc3090660cd8e0c613915
441	1	hagi	ˈhagi	v	wrestle	1	f	vulgar	b5fd1cf8319766f22e39537540ac0021750ae0b1
442	1	hahehba	haˈhehba	n	heart; soul; mind	3	f	vulgar	86f7886027fe21af89a095962cae6b7270bea613
443	1	hak	hak	v	smack	1	f	vulgar	18ae01224db14ea7123410e969b434c6e2ae6668
444	1	hakh	hax	n	journey; tour; voyage	3	f	vulgar	ca7fce6a55ab1d8d8f7a2cda9c84f3f577213aa8
445	1	hakheyta	haˈxejta	adv	well	1	f	vulgar	ca73a94cea9f23767a8f5a4a1d6617f0db2be2de
446	1	hakhnalb	ˈhaxnalb	n	afternoon	1	f	vulgar	cb398da0924897229121350ac83b40cbb66d163c
447	1	haki	ˈhaki	n	butter	1	f	vulgar	55fb67028aa4847c31b9daa9cebca2937d62de54
448	1	haksad	ˈhaksad	v	sip	1	f	vulgar	861c9e8a1cab529d40ef0daf13cee9867522302c
449	1	hakso	ˈhakso	n	fluke; accident	2	f	vulgar	3842a9f47910ae2b93b8fb14b72c6b42c17b1561
450	1	hal	hal	n	plan; strategy (plan)	2	f	vulgar	da47cf19de3445ea38487f1f15b5c22948afdd3e
451	1	hal	hal	v	plan	1	t	vulgar	bd0410987c7b0ab5d4657a05c15462a74457f7d8
452	1	halch	halʧ	adj	elegant	1	f	vulgar	12e32ef91b6b04cf700a09b65c3515df10259925
453	1	halkh	halx	n	hunger	1	f	vulgar	cf140f7d1c12ebe6bdf9d0c8570025539d579508
454	1	hall	hall	n	coal; charcoal; fuel	3	f	vulgar	4c518bb7db795c68dff564da713e0a40947a7612
455	1	halli	ˈhalli	n	period (duration of time)	1	f	vulgar	6c3c649de561808a7f70a3b77bc8d28145623746
456	1	hallu	ˈhallu	n	lesbian	1	f	vulgar	b3a466a5b81884a840f084bb4a52192735022aa8
457	1	halp	halp	n	bruise	1	f	vulgar	47d3ecdc7be61019e6b8e17df2df6afd5f9ab5e9
458	1	hals	hals	n	way; style; route; direction (way)	4	f	vulgar	845552e311d77cbbf2f853a331d6d014b10c9049
459	1	hanba	ˈhanba	v	blame; accuse	2	f	vulgar	315a3daf931ce362e62b74b32eff6c4e5749099b
460	1	hanbailp	hanˈbailp	adj	guilty	1	t	vulgar	8a388d2f4bca1d49b458f11e3d93b34368b6379b
461	1	hand	haⁿd	n	god; idol	2	f	vulgar	7518c6f958eb7dfc3f50dfc2ac3478d99685f9ef
462	1	hane	ˈhane	n	sanctuary; haven	2	f	vulgar	aeb3271e34365f3d08ab8302749c66036a666f50
463	1	hang	haᵑg	n	limb	1	f	vulgar	a0863095ce7a31d90f47a4fcc611128be6c7e734
464	1	hangas	ˈhaᵑgas	v	reject; veto	2	f	vulgar	953522860a3326802f6f402948e3c98a9aa2be82
465	1	hange	ˈhaᵑge	n	scout	1	f	vulgar	d2f5c4e3dff8bcb10719349b61076ee059a2c43b
466	1	hangu	ˈhangu	adj	loyal	1	f	vulgar	8550bd5c2313c339f967d45cda2591315c6cd735
467	1	hanhu	ˈhanhu	adv	least	1	f	vulgar	ebca7652ec447ef96224287cd391ff0bf8f98ac9
468	1	hankh	hanx	n	lobster	1	f	vulgar	dbb1135822343c228b79cb6e94dee0cf816996d2
469	1	hanw	hanw	n	stage	1	f	vulgar	318e0fad6dbd28c26fca7b92d579ef59e0e45ee4
470	1	hapkha	ˈhapxa	n	credit (of money)	1	f	vulgar	b11c4a35f801b0068e88977c1ce12b093f0a07c8
471	1	hapte	ˈhapte	n	column; pillar; mast	3	f	vulgar	a58c5e3675387ab12fdb945a54f8cd0074d516a2
472	1	has	has	adv	about	1	f	vulgar	1fe77f0d8b0d9701f6c2030df4b15c90eedf527f
473	1	hask	hask	adj	deep	1	f	vulgar	8cbfb0476a98651187d25bd5b970f787aac64278
474	1	hast	hast	n	controversy	1	f	vulgar	803173d6d027b218d265f1c50e8b9d8e50148884
475	1	hats	haʦ	n	cart	1	f	vulgar	89ecb4402094fd2521d6d115efab6d3d5173e129
476	1	hatu	ˈhatu	v	crawl	1	f	vulgar	abee91ee8140c5c18138e9236ba6cd7216706946
477	1	hatyupki	haˈtjupki	n	game; sport	2	f	vulgar	92b6a73b8220278b562662f6c308705f43149ec0
478	1	hatyupkilch	haˈtjupkilʧ	n	athlete	1	t	vulgar	1c70dd2d8fd34e4dbd9786b481c093927d611cdb
479	1	haws	haws	n	stitch	1	f	vulgar	bd393ec876be7cb0db603c18957bda139acc96e4
480	1	hayi	ˈhaji	adj	serious	1	f	vulgar	1f27bdb551cc5b5cb3347786cf4814289642705a
481	1	hayk	hajk	n	wall	1	f	vulgar	4969af1f891822ab675428cf456afd7c6f6a9a17
482	1	hayl	hajl	v	swim	1	f	vulgar	0a4fcf7e302a758d7c7494a6e2def42e6dd3d25c
483	1	haynatn	ˈhajnatn	n	platform; balcony	2	f	vulgar	440dfd2807ab05051bfb45e8052d7ec17fd29210
484	1	hayo	ˈhajo	n	ammunition	1	f	vulgar	7bd032d15b5a4e32628f8718c9e8b09c32197b12
485	1	heb	heb	v	cook (heat food); cook (prepare food)	2	f	vulgar	5fbb7e3946df42391996548b3ae1e8b655349a62
486	1	hebeksi	heˈbeksi	n	ice	1	f	vulgar	2caabe9e95726855424def8e322b52d2e2f4349e
487	1	heblald	ˈheblald	adj	private	1	f	vulgar	bf85aea441a2df5a93456dac5431022b304c88ac
488	1	hebsa	ˈhebsa	v	stir	1	f	vulgar	2bf3f7d2d27eaf1565f3e4cd134bb5dae6478427
489	1	hebulch	ˈhebulʧ	n	chef; cook	2	t	vulgar	bd96bd81855bc265aeea1a5ccea87334fcfeb780
490	1	hech	heʧ	n	tense	1	f	vulgar	6115638e4474db9a2a133449608618c75fe205fa
491	1	hed	hed	v	brag	1	f	vulgar	f184d76cebfb3df8a52fa7b6bb840241a5b6d7fa
492	1	hedn	hedn	v	look out; watch out	2	f	vulgar	2fd5296e290d5f150e90e7352d70432d43bc5d2f
493	1	hedung	ˈheduᵑg	adv	soon; now	2	f	vulgar	33886679fb2dad5d3257a013700e95b322ea17e1
494	1	hedya	ˈhedja	n	goose	1	f	vulgar	ccaafbc9df269c9de87c40f6bb81bc9e66f9faf6
495	1	hegch	hegʧ	n	document	1	f	vulgar	0b30754ee787845ef2229c0b46ef00c2bcb89fc5
496	1	hegi	ˈhegi	n	semen	1	f	vulgar	b9f4c4d42fa9bb8a25bcb734addb11c11a7c949c
497	1	hehi	ˈhehi	adv	ago	1	f	vulgar	cd3a01a610f45137bcc623fad519eb0989ebc876
498	1	heho	ˈheho	n	hut; shack; shed	3	f	vulgar	91d0c7cd22a8f924d974302eeb5f050ec6b7fb0a
499	1	hek	hek	n	formula	1	f	vulgar	ed5acb4bb2556f4d09364291c5001d66a6d51f32
500	1	hekhge	ˈhexge	n	casino	1	f	vulgar	34d99fbe453d8607706c234b64d023af67d692a6
501	1	hektsi	ˈhekʦi	n	rod; shaft; bar; cylinder; pole	5	f	vulgar	1900a65ea529db3283ae8c41ac37619a819298dd
502	1	hel	hel	adj	high; tall	2	f	vulgar	f5b44dc6505a59212d60b389171989a6127c1567
503	1	helch	helʧ	v	complain	1	f	vulgar	69422aaf8c88170b8d97cf2a335dfb685d6fe0cc
504	1	heli	ˈheli	adj	perfect; pure	2	f	vulgar	67d2de4664d81e9b750b8158beb4bfdd9a118c12
505	1	helkal	ˈhelkal	n	structure; system	2	f	vulgar	6ad5bd34ba9ff678b68b5b6b2ee93a7d7c4d7bdc
506	1	hell	hell	n	tornado	1	f	vulgar	42e0f3bc71fe2a7ac6dc7c4a1fc6352126f319fd
507	1	help	help	n	sibling	1	f	vulgar	f32e479fd4a0730c516dc05614afb680357ef6ec
508	1	hels	hels	v	pinch	1	f	vulgar	1fd410235e0a7b00bb868b2d4b041d5c65cdc922
509	1	helt	helt	n	spike; stake	2	f	vulgar	7676e6d0f246f8df5f8831f29d2ff1052a86d0de
510	1	helts	helʦ	n	dagger	1	f	vulgar	37bf33e393c0afa66982ae7e4a0d58f629c50f9a
511	1	hend	heⁿd	prep	according to	1	f	vulgar	1fad2be2105fd3becdfdd240c8334bbbfbad670b
512	1	heng	heᵑg	n	ethic	1	f	vulgar	7e6706a361abbe96cf86b89f383fcca59099881f
513	1	henkh	henx	n	protagonist	1	f	vulgar	0c1f570d6cd9cbc71246a955a12d059f9a56fc3e
514	1	hepeyge	heˈpejge	n	dignity	1	f	vulgar	7faae988617289381c98b254f28000597bdf50a3
515	1	hepi	ˈhepi	n	whore	1	f	vulgar	70fd9b473a18114c9bfad0e71f5e3cea314592a0
516	1	hes	hes	n	blasphemy; heresy	2	f	vulgar	f29cf3b9d608c84f0fd7f068fbe6b800e608fb95
517	1	hesi	ˈhesi	n	void	1	f	vulgar	5a044377b740aaae36b37692d4c5c5f66a49512a
518	1	hesk	hesk	n	cult	1	f	vulgar	a56f7476feff9a1f13515730fe536fa7577b6e90
519	1	hesoko	heˈsoko	n	volume	1	f	vulgar	ed3b8f7f17e4d01a1c96ad5892ea545df97aaae6
520	1	hetbok	ˈhetbok	num	zero	1	f	vulgar	f725449d95088f2355195eab9361c8f5187513e7
521	1	hetkhe	ˈhetxe	n	speed; velocity	2	f	vulgar	09ff14db44edcc1968bce99b84a54bf042444c60
522	1	hetn	hetn	n	patient; victim	2	f	vulgar	e4cea6ca4f7e5a22610192a199ac25136d5ee357
523	1	hets	heʦ	v	prosecute	1	f	vulgar	3421920e760aacf65dac1f62f508fb10d3a738ef
524	1	hetsilba	heˈʦilba	n	mail	1	f	vulgar	1d52e437483b631c109bdb3f4c8c92431ce25190
525	1	hetsnid	ˈheʦnid	v	vow; swear	2	f	vulgar	0c2a9703d390f3aabbd8c7902fe31508e14dfa0c
526	1	hewch	hewʧ	n	goblin	1	f	vulgar	00c38441fc330d7c34dc047ea9a568783940b753
527	1	hewsi	ˈhewsi	num	second	1	f	vulgar	6036b8baf8a783c8186757284c951f998e6ae21e
528	1	heyk	hejk	adj	violent	1	f	vulgar	3cbc5ca866431d47f4514c3a2bda4c6a00eab572
529	1	heyla	ˈhejla	n	hood	1	f	vulgar	19156be7ee97008256d4139b0e7763008ab9fb53
530	1	hi	hi	v	feel (perceive; sense); feel (sense by touch)	2	f	vulgar	dcf0d3fcc9e70035e20edec89a8a13e3541d5718
531	1	hib	hib	v	cause; induce	2	f	vulgar	5abafcda81ba78929b4e044388c94648cdac2988
532	1	hib	hib	n	cause	1	t	vulgar	58ba37ca413906bf3c8042a524cbdf0e5955eb9c
533	1	hibn	hibn	adj	last (final); last (previous)	2	f	vulgar	56645ad087112471b6f671f1f6bc5d1025021536
534	1	hich	hiʧ	n	orc	1	f	vulgar	97dae236b692d0311b2d4b182a90b8b36515ae7b
535	1	hichsu	ˈhiʧsu	v	rally	1	f	vulgar	aca1b4fec491894c7714524ea91befc88d669d0e
536	1	hid	hid	prep	on	1	f	vulgar	e48ec1dde3bb22c0ea5598352f858b5451d96ed9
537	1	hidyodn	ˈhidjodn	n	mask; veil	2	f	vulgar	43d485d4cbdf264ebd18a7f2cfb3c11696e7b8fe
538	1	hig	hig	v	pull	1	f	vulgar	27f464f2668bac3aa9114fc79afbc12dfae48d9e
539	1	higch	higʧ	v	describe; define	2	f	vulgar	63a3d25d3e546a57aa2c052666bd02597ad03ec0
540	1	higch	higʧ	pron	her; it (f.)	2	f	vulgar	be97d6c20775512d4bbd4d879f2e2d7bec1c1d9b
541	1	hihlats	ˈhihlaʦ	v	arouse	1	f	vulgar	ce1df1ad82277240b437d868837ebce7f3ab88d2
542	1	hihwuns	ˈhihwuns	n	mafia; mob	2	f	vulgar	a7decd888d536d0bf18db6ad7ad21401e12baf98
543	1	hik	hik	n	effort	1	f	vulgar	55cccbc23c41e38dec2dba4174bdf8f4e4d4e754
544	1	hikh	hix	n	snow	1	f	vulgar	f785eb6372ce9aa237b727ed6ab8d36c39280923
545	1	hikh	hix	v	snow	1	t	vulgar	9d3c39ab5c1bb7ea0307b858ca113a258d9abbac
546	1	hiksa	ˈhiksa	v	faint	1	f	vulgar	69c856e5284525f335ae39c39efeeb0a1922d32e
547	1	hil	hil	n	flame	1	f	vulgar	7d2178cf1e3a942e0fd58cbe8c9ac15dc54e7bc4
548	1	hilch	hilʧ	n	baby	1	f	vulgar	fdc4490ea38780e0c86c52f351c9dae977ce5e80
549	1	hild	hild	v	intervene	1	f	vulgar	5e6df2e18983cb38b2c0c5b7efff4eabfffe4e09
550	1	hilhonu	hilˈhonu	n	sweetheart	1	f	vulgar	23ca6f8828d78492fd9d53c079e3624684a15a7e
551	1	hill	hill	prep	of	1	f	vulgar	e94b4959ae9a031b50533651290763d439dc26f4
552	1	hilp	hilp	v	compromise	1	f	vulgar	c62201b734864c61f0ff49911260bc5c3ded72e1
553	1	hilts	hilʦ	n	mess; rubble; debris; junk	4	f	vulgar	dbdb66a361c99c522590c686c6fd7453e4261340
554	1	hiltsi	ˈhilʦi	n	kink (sharp twist)	1	f	vulgar	30f51bfef68301b4f72ac5130d9836407c910109
555	1	himb	hiᵐb	n	fur	1	f	vulgar	cebd1b28b6be6a68b9dbad0f3b56be191a8b3dad
556	1	himb lag	hiᵐb lag	n	wool	1	t	vulgar	5f56eadf4fc0516265d2e4fc73352840148ee18b
557	1	himb yatinyo	hiᵐb jaˈtinjo	n	pubic hair	1	t	vulgar	5548926c2296a738223f7fdb95de5146dcc2b1a5
558	1	hinchug	ˈhinʧug	n	bachelor	1	f	vulgar	66503469ed76ccc4086bbfa20e32a059b4f1c685
559	1	hind	hiⁿd	adv	just; hardly	2	f	vulgar	377e2cab8e13e9642f70229bfdb135701a164c56
560	1	hinde	ˈhinde	n	cannon	1	f	vulgar	8712524e746aba1150f295b89b0a83c34f838639
561	1	hing	hiᵑg	n	spoon	1	f	vulgar	bf3a2baf5f3d4a4ea9662f1c1fbdbb10a69899d9
562	1	hinga	ˈhinga	n	archive	1	f	vulgar	72c1eacde1cf87f740a0201a4dd20418b6df8e8f
563	1	hinilp	ˈhinilp	n	lecture	1	f	vulgar	410c9faa574ab3292002df66500391e361ad6f89
564	1	hinnob	ˈhinnob	n	virgin	1	f	vulgar	3fd2dabfbf083c80c9f3e08175949cc780150802
565	1	hins	hins	v	bore	1	f	vulgar	93989d43b360bc1f487f1a465158c24bdf2ab245
566	1	hinsi	ˈhinsi	adj	boring	1	t	vulgar	30e894f10568e9da5467505eac27ab1c8e5124ce
567	1	hinu	ˈhinu	v	sew	1	f	vulgar	1201ca1a0f1ca5fcc23a56e6c80a1ffb5ec2d5cc
568	1	hinw	hinw	v	stain	1	f	vulgar	cad7d15394cd0fe9a5c968444b1f8c6a381c7a8a
569	1	hipkhi	ˈhipxi	n	dump	1	f	vulgar	38b78c0162db7fc5a5d11027980e708e9848827b
570	1	hipwi	ˈhipwi	n	surface	1	f	vulgar	e8ec7653a3bf741e0e7677cb0e80c03718778a4c
571	1	his	his	n	ball; bullet; circle; wheel; ring; sphere; disk	7	f	vulgar	bdf56f305f1f2721dfd77ff2029c84ebe60eabb4
572	1	his mbamb	his ᵐbaᵐb	n	eyeball	1	t	vulgar	e434bcc7f32e485717754ca847498d530c082e29
573	1	hisk	hisk	v	last	1	f	vulgar	bbfb52e5dce5f5097d15533df69d5a0f8fd7af4f
574	1	hissa	ˈhissa	n	fury	1	f	vulgar	360e01490d28435ddddc145a7577dbd9fa7c5c1c
575	1	hist	hist	adj	former	1	f	vulgar	9d57a3ecaf59be374a0a54e2dd812f198d301110
576	1	hiswi	ˈhiswi	v	retrieve; bring back; fetch	3	f	vulgar	3ae3540bc45f136626068f4ced63fed96f724892
577	1	hitchek	ˈhitʧek	adj	ironic	1	f	vulgar	db23b9caaeab4934b99bf8a9be7d7463c3a707db
578	1	hitn	hitn	n	grave	1	f	vulgar	905ecab0a12d43a21989ff8e4c2bba1e92b4e8fe
579	1	hitnuk	ˈhitnuk	n	graveyard	1	t	vulgar	fedb2f39bbb0039dd2263b2336c925be96f0f89a
580	1	hits	hiʦ	n	shame; stigma	2	f	vulgar	8a35ae8f971ae622942d3c99a708fcfa19f16c9f
581	1	hitsi	ˈhiʦi	n	class	1	f	vulgar	9d532412bc5bfaf727a891721764d7c79d394f5a
582	1	hitsi mbing	ˈhiʦi ᵐbiᵑg	n	lower class	1	t	vulgar	acb8ac6461b8be499408a435f45975c869758838
583	1	hitsi nal	ˈhiʦi nal	n	middle class	1	t	vulgar	622a051398954d848b99936678b1d88338525568
584	1	hitsli	ˈhiʦli	adj	volatile	1	f	vulgar	ab531ecb748aad23907b68c93557e4010b72a506
585	1	hiu	ˈhiu	v	sweep	1	f	vulgar	0b6c5f4f481b986d648db357594ad7af496fe91f
586	1	hiws	hiws	n	fork	1	f	vulgar	7c9e8105fea305df5e63d15e148daba2f6d19cf7
587	1	hiwses	ˈhiwses	v	practice	1	f	vulgar	e9fe4860b57f2d3134cf7c96244d86ef4c34c5b9
588	1	hiwts	hiwʦ	n	pipe; vent	2	f	vulgar	720675b1d93c0dd54e139819dbb910cbb620ffc7
589	1	hiwts wal	hiwʦ wal	n	throat	1	t	vulgar	7f8b7ae9e4d6406eb044d41461adcd997c012a14
590	1	ho	ho	pron	they	1	f	vulgar	64d50f8cc636415ebcb81e855f5e6932bacf3d31
591	1	hoba	ˈhoba	n	bit	1	f	vulgar	4ce0bbbeb33dc343a54768bcb60db747e59c12a4
592	1	hod	hod	n	force; leverage	2	f	vulgar	7ef6f25529a628cbcd6163accdf08e259b8ea55c
593	1	hog	hog	v	feel (sense by touch); feel (examine by touch)	2	f	vulgar	a51700f4bf4873e55c11b153d925166c54c73f21
594	1	hogch	hogʧ	n	pasture; prairie	2	f	vulgar	66191c27da8f4dc361c1ec8ef3dcf7251b800058
595	1	hoge	ˈhoge	n	pen; pencil	2	f	vulgar	9e7e0d62d373d16eca6ba7801515ddbbe232a8c8
596	1	hohkuk	ˈhohkuk	n	rival	1	f	vulgar	4c0b542341c1e8b0c71ed9802e3827ff49a371f8
597	1	hohlid	ˈhohlid	v	spawn	1	f	vulgar	1da0532575e03730650e2090b22e1ad65a9cb953
598	1	hohohu	hoˈhohu	n	taxi; cab	2	f	vulgar	684dee047118e1aae59e40b34335681e1a1cac3b
599	1	hoi	ˈhoi	adj	arrogant	1	f	vulgar	8789b305f22afa42c0eb7d280266b3ba074df08e
600	1	hokh	hox	v	expose	1	f	vulgar	cd51edb8a5ae1136f88d1850e1446eaab0b104a2
601	1	hokho	ˈhoxo	n	angel; saint	2	f	vulgar	a05a97c1ea9ac9babc79a6c910d7330991e39479
602	1	hokull	ˈhokull	n	dove	1	f	vulgar	302464cd8fcba0f1add637a7b19a9547a4c6f924
603	1	hol	hol	num	ten	1	f	vulgar	67e7832a8abded17eb444af0fd3551636bb0682d
604	1	holbu	ˈholbu	n	clown	1	f	vulgar	7ccffa792983be28ef4c311ab4b50b3e37422ee1
605	1	holch	holʧ	v	scream	1	f	vulgar	418a2156fedcf968b5e90c4166ef91d53f6f6972
606	1	holheg	ˈholheg	n	cartoon	1	f	vulgar	2823b85535d7706a3659d1df8c4aa74844ab70ac
607	1	holhuk	ˈholhuk	v	dispose	1	f	vulgar	d29c6dc92c321fc07ee9059ae2c214eae4b54775
608	1	holi	ˈholi	v	situate	1	f	vulgar	9defdc867478e1e368eafba35c70ad6fb4b5f215
609	1	holl	holl	v	compel; oblige	2	f	vulgar	63e842d1c94489830661c94eba47512108d1d1da
610	1	holp	holp	v	tease; mock	2	f	vulgar	a17e4b495aeabc6ff2644e89b0b96da34d4f1de0
611	1	hols	hols	v	quote	1	f	vulgar	17d7101f3a92e60746ce42ba78ce4afcf4666d4e
612	1	holts	holʦ	v	cough	1	f	vulgar	50bdebab3e4057bbec254be87730170230dc8c9d
613	1	homb	hoᵐb	n	pistol	1	f	vulgar	24edfa2dbeead7867b52521f44986b925e2af33d
614	1	honans	ˈhonans	v	prove	1	f	vulgar	c373f18a86e76c663e674e9d0b592fa166c92b2a
615	1	honbi	ˈhonbi	n	vine	1	f	vulgar	c3d3e675a038f0d81808c7f74d78024d3acfbfb6
616	1	hond	hoⁿd	v	shake; rattle; vibrate	3	f	vulgar	11aae14cdee54d0bd0a0f4cf863bbc44de3615fc
617	1	hondub	ˈhondub	n	hero; idol	2	f	vulgar	cd9fd8f375817c7795c1e5b0cdf746a2841bcca5
618	1	hong	hoᵑg	n	ally	1	f	vulgar	9c363cc09769c52f38623b3d81507a488cb737ed
619	1	hongo	ˈhoᵑgo	v	choose; select	2	f	vulgar	5eb57f14253fde5ec2ed463d605b3ae2ecb8a97c
620	1	honnoyk	ˈhonnojk	n	shade; shadow	2	f	vulgar	a70585db99eb74a34093597cf6cee958be619712
621	1	hons	hons	adj	convenient	1	f	vulgar	72f3a3e164684768227eb49c77204c1e044bd308
622	1	honw	honw	adj	wide; broad	2	f	vulgar	e1042c5c2945153d5fc1bcfc92ac3c3a0e08b97b
623	1	hos	hos	n	energy (strength; stamina)	1	f	vulgar	f43cd25b1ec9e7fcd144e45d1cace76020b4495f
624	1	hosk	hosk	n	guilt	1	f	vulgar	326088237d9596977038f45db2840484fa4503eb
625	1	hosopta	hoˈsopta	v	hope	1	f	vulgar	764ed83f10ea3cdf4d650ed8e19c2f0a7ca76032
626	1	hosopta	hoˈsopta	n	hope	1	t	vulgar	b60dc90579edaeedd5169be92c91b41843f26217
627	1	hoti	ˈhoti	n	candle	1	f	vulgar	a05acd4f4eb9e9ca7447bad631209154eb26ed4e
628	1	hotn	hotn	v	mimic; mock	2	f	vulgar	bf439ed6e01f4119558c6e77bb638a48cf4e77a7
629	1	hots	hoʦ	adj	sorry	1	f	vulgar	9875b2145a950de3859c24aedf637e259d9dd5c1
630	1	hotto	ˈhotto	n	pornography	1	f	vulgar	29345ee7c6080391cbe57d00881e7a121368ccd8
631	1	hows	hows	n	niche	1	f	vulgar	b2d6f81f1d49250f687369a7bded75fea3865668
632	1	howsust	ˈhowsust	adj	static; passive	2	f	vulgar	a07eb13b75b61162b59aded32cef52238313f9d4
633	1	howts	howʦ	v	bake	1	f	vulgar	fea13e0e682deb6057994c9821e04ddfb4d0a0e5
634	1	hoyaylo	hoˈjajlo	adj	cute	1	f	vulgar	b5b3b60b387294ee471b9e453c184401f84af7bc
635	1	hoyge	ˈhojge	v	leave (depart); depart	2	f	vulgar	c3d3a7af7b4e1949139d08f98ac87255dfda57d7
636	1	hoyi	ˈhoji	n	garbage; trash; rubbish	3	f	vulgar	bd514d4faaae3623a5d4bfa19de834f71d52a4cd
637	1	hoyk	hojk	adj	physical; tangible	2	f	vulgar	1f9e787dd0bf595dc685f80010eb29b9049bf525
638	1	hoyl	hojl	adj	rich	1	f	vulgar	b7ab34be524a8e9a3bec98ba7560475cb21421a5
639	1	hoytis	ˈhojtis	n	fang	1	f	vulgar	83c2403436ff5ee9cff11cbbea3ae6998cbb4234
640	1	hu	hu	v	try (test out); test	2	f	vulgar	8e23f1c2d4f256f52b40a35e822cbad32da18918
641	1	hub	hub	n	coin	1	f	vulgar	be493e6e2beef322fb3cb66bdc2b1426c175bf00
642	1	hubins	ˈhubins	n	word; name; phrase	3	f	vulgar	1b05d47a493ed250dd5c16588ac0e7d8097a301f
643	1	hubins	ˈhubins	v	name	1	t	vulgar	da12846ec728e40f41f6a6d4591061af1a16728b
644	1	hublolch	ˈhublolʧ	adv	often	1	f	vulgar	69ed28c69e775b98643cd3027a5a7452f966eba2
645	1	hubn	hubn	n	palace	1	f	vulgar	4bd760ac8959f4e67b20935bcfa036e9cb0c9a74
646	1	huch	huʧ	n	colony	1	f	vulgar	09cab7e603b76da22cc6b73105addc0b759670b2
647	1	huchols	ˈhuʧols	n	fertility	1	t	vulgar	88fba71ed663f2e4b3028a303eb068927416cc8a
648	1	huchto	ˈhuʧto	n	plague	1	f	vulgar	b70024aa9104e7f0abe756ed8b1a75b8fcdd976c
649	1	huchul	ˈhuʧul	n	length	1	t	vulgar	16301fbfbd51376c5084478b0a6c0f2a22ae536b
650	1	hud	hud	n	tribunal	1	f	vulgar	e2c585fdc52e8db12a4e005b604e74e7fc1d0b23
651	1	huelt	ˈhuelt	n	happiness	1	t	vulgar	86a750d8769b24bc01b7ed6843a30dde9dfb1e78
652	1	hug	hug	n	vocabulary	1	f	vulgar	202b382a663d0922e46c254da1b273461264db79
653	1	huginne	huˈginne	v	cover; protect	2	f	vulgar	27969b057ca86f25e4275010809bdc14d1ba451b
654	1	huha	ˈhuha	n	desert	1	f	vulgar	dd3168068ef69438deaa1381463db4343d8f710b
655	1	huhel	ˈhuhel	n	height	1	t	vulgar	27027256ed9510dcae50d4d9702a036e4d34896b
656	1	huheli	huˈheli	n	perfection	1	t	vulgar	feb3e395a55fbde3413e324b4751e13a036ecd4e
657	1	huheyk	ˈhuhejk	n	violence	1	t	vulgar	8376176a9d2dc690ad59c997d5b73585209f7508
658	1	huhitchek	huˈhitʧek	n	irony	1	t	vulgar	f07940146e2dfd3850fb4ce374f22b77f454a15d
659	1	huhiwpu	huˈhiwpu	n	hazard	1	f	vulgar	06b4ef34b6e5ce797e26a0c3d0759cdc5444d1c7
660	1	huho	ˈhuho	v	ridicule; humiliate; mock	3	f	vulgar	a0c6cf0d2b0efe58a4b5fa11d9b9fcd4cecaab13
661	1	huhonw	ˈhuhonw	n	width	1	t	vulgar	f8a5606a27d8eb6894f9b1e2d1044af8609e417b
662	1	huhuls	ˈhuhuls	n	hallway; corridor	2	f	vulgar	0360d4f46f1af2da00d8cdb002fca2a1f96282f8
663	1	huhutn	ˈhuhutn	n	hierarchy	1	f	vulgar	5dbf641af0433a9ff3682590879835504ae9e176
664	1	huk	huk	n	passenger	1	f	vulgar	f3812a34ce2b867b32e463c4ac92a737117dc5a0
665	1	hukawu	huˈkawu	n	absence	1	t	vulgar	82a58b867ff03e41062625a094ad993fd7d5a2e1
666	1	hukebn	ˈhukebn	n	success	1	t	vulgar	0eb2895ac8d32cc4e7a494e84d86f8a5fbb3a06d
667	1	hukelb	ˈhukelb	n	strength	1	t	vulgar	ecc65a88aaa96a044278287fa9ee0cdca0ccb647
668	1	hukh	hux	v	bribe	1	f	vulgar	99ad622cb687091583aed75645030191ecbfcaa1
669	1	hukhenwans	huˈxenwans	n	distance	1	t	vulgar	691b4417b46c70428dbdd0f8a0cc3ea312ef793f
670	1	hukhno	ˈhuxno	n	universe	1	f	vulgar	71fb1ddb018311abacd713f6770ab049881ebfe9
671	1	hukhsu	ˈhuxsu	n	grade	1	f	vulgar	2273d2794ef9718834a578589ab9a2ac94e92b73
672	1	hukhu	ˈhuxu	n	foreigner	1	t	vulgar	e9fd5d680d3273bb89b29a8972195f7f58e36678
673	1	huki	ˈhuki	v	liberate	1	f	vulgar	0e3e64ea0299dfdb0249fa43f1fef432bf602b44
674	1	hukoyto	huˈkojto	n	skill	1	t	vulgar	50fae1a578339252dceb0bddb03b45aa2f74f74b
675	1	hukuts	ˈhukuʦ	n	possibility	1	t	vulgar	ee67302680195892f6c028387c1f465f9fbc7151
676	1	hulb	hulb	v	gamble	1	f	vulgar	b4622adb6aa592b44b857e0d5e5152a880923a76
677	1	hulbi	ˈhulbi	v	embark	1	f	vulgar	5b9c29634e99eab3d6d5442d1e2b3c228380cef3
678	1	hulke	ˈhulke	n	skeptic	1	f	vulgar	93c048b540d05cbafa44bc6f986bf6cac1cc8d8c
679	1	hulkell	ˈhulkell	v	provide	1	f	vulgar	298aadc857d013678b0c856e7d05f9b6b6dc5974
680	1	hulkh	hulx	v	stop; arrest	2	f	vulgar	b3b7d0c7129182c5073c0571dbc244121504214d
681	1	hulki	ˈhulki	n	furniture	1	f	vulgar	76cbe69f7f63a2f9230e3fa3e9f2770b28e9adce
682	1	hulp	hulp	adj	sharp; acute	2	f	vulgar	e5c1db20e4176c3bc584433f45e9148bf46e5525
683	1	hult	hult	n	society	1	f	vulgar	6be7d72bf18553dfbf63a35f3e01d06f4d34ee95
684	1	hulu	ˈhulu	n	knee	1	f	vulgar	805114b84a59bb5b534ea486c2a9520b02fde916
685	1	hululb	ˈhululb	n	fat (bodily substance)	1	t	vulgar	9a24de37fb42b95e3f8b76259d3f0d8b5c76be54
686	1	humbokhki	huˈᵐboxki	n	tension	1	t	vulgar	a537cc35c68a1baea55b8fb0352c8c7d08a2dff2
687	1	hunatn	ˈhunatn	n	beauty	1	t	vulgar	aac239c583a4b33e34c2e2af1ff0161e9ac3859d
688	1	hunda	ˈhuⁿda	n	nickname	1	f	vulgar	ad749868f9a5a7249653bf6a62cb706f9e39be3d
689	1	huneb	ˈhuneb	n	corner	1	f	vulgar	5e000ee7ac40826924e62cb15d95912f55d6bb9e
690	1	hunge	ˈhuᵑge	n	sickness	1	t	vulgar	c66c2feedd27e08c7ce9bede0503023fb7a7cf20
691	1	hungene	huˈᵑgene	n	difference	1	t	vulgar	0b8a44d56ca1f4fac286dd9450c02882ae6b3ea6
692	1	hungidn	ˈhuᵑgidn	n	anger	1	t	vulgar	4c08bc49dc1d7cb9059e8f910ea98a59774e7e62
693	1	hunhand	ˈhunhaⁿd	adv	aboard	1	f	vulgar	1b97f89385ee290a22a6f7eb03637987fb64058c
694	1	hunhi	ˈhunhi	v	nod	1	f	vulgar	3740e25be7ae8e204734833732972a86774bed53
695	1	hunho	ˈhunho	adj	polite	1	f	vulgar	107e115c39813968b95ae888e6c7394a439587d7
696	1	huno	ˈhuno	v	stand	1	f	vulgar	66022814c9680136792c2bd5e45085fdcb87aa5b
697	1	huns	huns	prep	upon	1	f	vulgar	e1955785edd25c117b46bf206dd6836c72030332
698	1	hunuls	ˈhunuls	n	sadness	1	t	vulgar	a375a4f442a36bf567f02f7eba9be5777b856c10
699	1	hus	hus	n	cell (room in a prison); compartment	2	f	vulgar	dd3858e9f2d9b6ea5194552b0f3e623873449bd8
700	1	huse	ˈhuse	v	kick	1	f	vulgar	31e26f144dbb709c714fe2f8c4bc6c981069536a
701	1	husi	ˈhusi	n	floor; ground; bottom (lowest part)	3	f	vulgar	219be1a80f1d5b98a28576851817fd8af34aad52
702	1	husk	husk	n	trunk (of tree)	1	f	vulgar	b6926ffec7fc1486bb773752384e5207278bbdd0
703	1	huso	ˈhuso	v	fall; collapse; tumble; topple	4	f	vulgar	0215acd8d9036025b208ce94e8210e9bfba9d895
704	1	hust	hust	prep	between; among	2	f	vulgar	ff166dd3511142da0eae1bc7ffba89cabb44426f
705	1	hustwend	ˈhustweⁿd	v	interrupt	1	t	vulgar	1ffd017bb429ec91a8bd9007c1b01cb16a39fc60
706	1	huswi	ˈhuswi	n	buttocks; ass	2	f	vulgar	cbec1499ca321d518102dd22632977dd2c98c261
707	1	hutku	ˈhutku	n	drill	1	f	vulgar	866aac7bc39294f3f1a00715ac3fa8d64606d36a
708	1	hutn	hutn	adj	major	1	f	vulgar	337f49a5b07052b52af56083600a455fbebe501d
709	1	huts	huʦ	n	voice	1	f	vulgar	231ef813599a99ae00d84debf4e69c2d2797607a
710	1	hutsall	ˈhuʦall	n	fun	1	t	vulgar	841eeec3aaa8de25c2116fde03c6c343459c34d0
711	1	hutsild	ˈhuʦild	n	ability	1	t	vulgar	0290ea7b5bada984e5e61cc849d837357642e27e
712	1	hutsilp	ˈhuʦilp	n	civilization	1	t	vulgar	cdea11e4e511f51918761973dce6ff6b3f064399
713	1	hutsung	ˈhuʦuᵑg	n	power	1	t	vulgar	abc6e0b13027b07bfe620668e6c7c5e12a38674a
714	1	hutto	ˈhutto	n	harbor	1	f	vulgar	d7234797f6235d4d413c1f24f8abff61e9f9f592
715	1	huwek	ˈhuwek	n	truth	1	t	vulgar	274f1ec704fa3b61f2937cbff344c8b54264e824
716	1	huwinbe	huˈwinbe	n	subtlety	1	t	vulgar	b3fc9f5f9a11247d4b0b3087a9915713b5ba8edf
717	1	huwis	ˈhuwis	n	darkness	1	t	vulgar	3b46c16e3e6facfbee5b5011ef3746c0ed12900c
718	1	huyenkh	ˈhujenx	n	moisture	1	t	vulgar	89767e4656103b3024249cb1fa96c68cd3dfd76e
719	1	huyl	hujl	n	potato	1	f	vulgar	b700dce048762f28d4571dc74d2ce95c5f35fbd3
720	1	huytu	ˈhujtu	v	assassinate	1	f	vulgar	26cb8bccb7430aa18f71f6780e077ff7a1b64723
721	1	huytulch	ˈhujtulʧ	n	assassin	1	t	vulgar	ce0d9fee19f18937847f91f35d705a63b91a1090
722	1	i	i	det	which	1	f	vulgar	dbd2e7e91e47c1892e718b772ca4d2c8655e413e
723	1	i	i	pron	them	1	f	vulgar	448d4ca9873013530085dd8c6bd82af3434fe930
724	1	i	i	pron	which	1	t	vulgar	13e6c0d9972074bb6d4995ff64932b2ffc1c37ba
725	1	ia	ˈia	n	center; heart; hub (center of activity)	3	f	vulgar	cb5d2205b5afcbed65fa00e576261113d6ef2756
726	1	ialt	ˈialt	n	rail	1	f	vulgar	1c8fe9d910ebbf42cd316ae540f5f0119ed4b564
727	1	ib	ib	v	work	1	f	vulgar	57f6ff53d7881651f457e2b6cdba72c12ebe1199
728	1	ibbeng	ˈibbeᵑg	n	trend	1	f	vulgar	90708d6a4fca4e737944164a5be59333c58973bc
729	1	ibbo	ˈibbo	n	tuna	1	f	vulgar	5bda5c6a50fc3da938170f722efd4bcc7b8b097e
730	1	ibe	ˈibe	v	edit; revise	2	f	vulgar	d7f3de0369a53dc4dd7a56d3355202ec64bae1e7
731	1	ibli	ˈibli	n	leg; foot; thigh	3	f	vulgar	7487929746e9440bcf3815a4dc8494e4def3869b
732	1	ibli kanw	ˈibli kanw	n	ham	1	t	vulgar	d2d4c2c3419710bc74d83d4c1bfbf9fc4ae4658d
733	1	ibsi	ˈibsi	v	act; behave	2	f	vulgar	c836c9f0d7dbdfea01ed459b405cf835a43a9b50
734	1	ich	iʧ	n	pub; bar (pub)	2	f	vulgar	a3ff311309e0753ca6d11e912be553051844e7eb
735	1	ichuhing	iˈʧuhiᵑg	adj	silent	1	t	vulgar	8e170fc9abf0dc9fb2477688548283388dacaac5
736	1	id	id	n	jersey; sweater	2	f	vulgar	8f3d577f7c85a333c55f6964e9937d8fe5ff96f2
737	1	ide	ˈide	v	bang	1	f	vulgar	55e1c86958aa4a3dbfc51c1924af17641ddacab7
738	1	idn	idn	n	bank; fund	2	f	vulgar	9a6965f65cc797e5a91a583a706f81ad68b19bd2
739	1	idu	ˈidu	n	illusion	1	f	vulgar	2980aa41825670903a257196bc7e6c0025f4d8eb
740	1	idyalt	ˈidjalt	v	nag	1	f	vulgar	d9b38b4035a4310ac4dc8e1ace0a1e09134215ac
741	1	idyi	ˈidji	n	radius	1	f	vulgar	01d31a4107227f0b996568dc4ded8e35706dcbe3
742	1	ig	ig	v	breathe	1	f	vulgar	f16fc3e9b8fcebb61de126a6018cca5d3703580e
743	1	igakhku	iˈgaxku	adj	drunk (inebriated)	1	f	vulgar	580c29b9271751bcba6f0a5664b45975daa8699a
744	1	igch	igʧ	v	keep (save; retain); save	2	f	vulgar	022519599bd6c27eb088da6bcaa22a95b27da6a8
745	1	igeng	ˈigeᵑg	adj	anxious	1	t	vulgar	020ad8a4a3952e03cde578eafa3a90dc5830a715
746	1	ighagch	ˈighagʧ	adj	fresh; raw	2	f	vulgar	2539fb58b252f0d47be47297b7354b5254b33cea
747	1	igi	ˈigi	prep	across	1	f	vulgar	f54b031df15ca1542412a9faf0a70daf198df757
748	1	igolli	iˈgolli	n	shrine	1	f	vulgar	00f6f96aa6af93560e4d3a70468e7ea5e388189d
749	1	igonkh	ˈigonx	adj	neat	1	f	vulgar	984b69210297def908a0e9ca9377eca9ee11c350
750	1	igya	ˈigja	v	flick	1	f	vulgar	c9db25423d1db6d932a420db51334f24100ba051
751	1	ihalkh	ˈihalx	adj	hungry	1	t	vulgar	5e049c152cffaad188e3205f42d9dd118fdf7cf7
752	1	ihast	ˈihast	n	temper	1	f	vulgar	e380873cb8eabdd13e80ec51405ab7c07665a79d
753	1	ihba	ˈihba	n	treasure	1	f	vulgar	7509608b8a0bdb0359bc0c88805c93690e163275
754	1	ihi	ˈihi	v	meditate	1	f	vulgar	b945afc2822efc75c936246ae3335f3fc7ad6bee
755	1	ihilts	ˈihilʦ	adj	messy	1	t	vulgar	7b4cb630b336a201a051d3ebe2e0f88d03828258
756	1	ihissa	iˈhissa	adj	furious	1	t	vulgar	6cdd48a435b7d3f7c1c4d2f32a721e5db496af74
757	1	iho	ˈiho	v	hang	1	f	vulgar	b27d9c3c6bf9d9f752dbc81827006ba0e55d60b9
758	1	ihwens	ˈihwens	n	glory	1	f	vulgar	9668583e5882a64fa2e2c60abf17edb256a4be50
759	1	iia	iˈia	adj	central	1	t	vulgar	e79a67e76e179df5db8669d845ddbe6665bd500b
760	1	iiwch	ˈiiwʧ	adj	bloody	1	t	vulgar	fcfc4fa21613fba1f41ec0387a7e43bd99793fe0
761	1	ik	ik	v	make; build; construct; prepare; establish; induce; train; rehearse; brace; evoke	10	f	vulgar	4bc39a8e004692ca314f5c6f32ec7afdc6ebe5be
762	1	ik yatinyo	ik jaˈtinjo	v	have sex	1	t	vulgar	fa63c552a6f4d65cda1231e962448bfb0af410b0
763	1	ike	ˈike	v	boil	1	f	vulgar	88e9f5c1a753bdfb2864323a8ebb0585075e99c9
764	1	ikh	ix	n	arm; wing	2	f	vulgar	740199966d539d4d6d1724c4b22870c37d34c36e
765	1	ikh ughotte	ix ugˈhotte	n	branch (tree part)	1	t	vulgar	c48d94d8e1e4a12cdd63e4c09e0d2f81eedc4d26
766	1	ikhe	ˈixe	adj	straight	1	f	vulgar	2f79b8ed14b9c64d37ec17fd9118c4bf7387a3f7
767	1	ikhil	ˈixil	v	sigh	1	f	vulgar	7b54a1c7392da128b92a07f881e604e1d5fc329b
768	1	ikhkull	ˈixkull	n	kit	1	f	vulgar	f6a2a8912c29028ac2da114ce01a43a9d2c5f9c5
769	1	ikhnaki	ixˈnaki	pron	everyone	1	f	vulgar	9831405a6fc08792cd5429910eb4cdf6ae1e1fc2
770	1	ikhnall	ˈixnall	v	rise	1	f	vulgar	c8cf57f5b2a60630c2b780e1acfbebc98c8ceb9f
771	1	ikhsiguk	ixˈsiguk	n	expert; specialist	2	f	vulgar	f165c53f4578634aa08035ac44959f8f2908dffd
772	1	ikik	ˈikik	n	bra	1	f	vulgar	a815b2b9ad2965de0e91194dc71b3fff185a580d
773	1	ikonw	ˈikonw	adj	lucky	1	t	vulgar	261161ed45858bf314d40f97a39dbf3d5dda6351
774	1	iksi	ˈiksi	adj	blank; plain	2	f	vulgar	e7dc7da4cb819912b22b214676341e40d8535097
775	1	iktso	ˈikʦo	n	lever; pedal; knob	3	f	vulgar	136af6063944169c78d4d32dd6c91f745ead0f35
776	1	ikudyi	iˈkudji	adj	risky	1	t	vulgar	21dbf7672028759eed8be3335546b640a75a830b
777	1	ikudyi	iˈkudji	adj	dangerous	1	t	vulgar	e3f9413c55e1d274676055f255c438823cb4bf44
778	1	ikugch	ˈikugʧ	adj	hot	1	f	vulgar	35fce6c6849fd6b9895cc3e26b92b98b1318b5a0
779	1	ikuk	ˈikuk	n	factory	1	t	vulgar	760ec422a92b2ecfa1b1c257c601a5f18443f274
780	1	il	il	n	paper; magazine; contract	3	f	vulgar	8d44464eecabe5207d33e2993962930facc97c83
781	1	il lanpidi	il lanˈpidi	n	foil	1	t	vulgar	0d615c0c3e4b088b01cbeebd7927845897084517
782	1	ilaltseb	iˈlalʦeb	adj	comfortable	1	t	vulgar	82fd3a010b57ccf49c6bd7ef1288b70c06bd9510
783	1	ilb	ilb	n	traffic	1	f	vulgar	011491ec83b3074747c37e11ff1c1a35448bd51d
784	1	ilbilt	ˈilbilt	n	sword; blade	2	f	vulgar	4a837544518320bea2db30a63ac4d9c20cca966f
785	1	ilchold	ˈilʧold	n	statistic	1	f	vulgar	e5c2dc1a59abbf4f54d71948c3b6619b527c81d1
786	1	ild	ild	n	day; date; light; world; earth	5	f	vulgar	eed318baef919a724715a40969aa406983cf0225
787	1	ilkh	ilx	v	bark; roar	2	f	vulgar	6bfbf5fdcf2449dcf21dfc83435055c9468d9df6
788	1	ilkibbi	ilˈkibbi	v	hate; resent	2	f	vulgar	192fcc1a3e36972707dc11d69f2c7af53e2961be
789	1	ilkibbi	ilˈkibbi	n	hate	1	t	vulgar	1b9aba0e41611561fa5682740875b044ff20a1cb
790	1	ill	ill	n	mud; swamp	2	f	vulgar	6c8e5afd164a47a0ed906a42a54cee3488f00cf0
791	1	ilopyo	iˈlopjo	adj	bright	1	t	vulgar	26ddc5ba2d66f3fc6d0224df3cd9f7819682b79e
792	1	ilp	ilp	v	exist	1	f	vulgar	0c0dc2d294143408fadf031216ad3eedaa188e06
793	1	ils	ils	adv	less	1	f	vulgar	85d0c533cda33bc357c1565ee3a4a4c7de528574
794	1	ilts	ilʦ	adj	awful; terrible	2	f	vulgar	9a7c65e720a64eca78626884ff8691ac7f5f53ce
795	1	ilu	ˈilu	n	scale (skin of reptiles)	1	f	vulgar	4d062f44b14847d86f19ce2e4e838ec65b1d729b
796	1	imbaha	iˈᵐbaha	v	devote	1	f	vulgar	f03ab86db339d006f0fba1d5e0d920d8ec9ffaed
797	1	imbis	ˈiᵐbis	adj	healthy	1	t	vulgar	9c07ac66506e105aeb2d3acf326f9a6d1d407748
798	1	imbolp	ˈiᵐbolp	v	hug; embrace; cuddle; huddle	4	f	vulgar	2c3bd851c80ac0c727970accb6bbb18552251db0
799	1	imbowts	ˈiᵐbowʦ	adj	fashionable	1	t	vulgar	95c322013d5666c7811278d5d8d559ff6ce87adb
800	1	inbudn	ˈinbudn	v	like; love	2	f	vulgar	3c1d594d103e53ca0b6047fbf0b3983558e1313d
801	1	inchibn	ˈinʧibn	n	pandemic	1	f	vulgar	580e0ce8dc8e59dff94e504409adc547546a1ff3
802	1	ind	iⁿd	n	recipe	1	f	vulgar	ffd2e8c54fd5f32e3b2ac10086dfacd5a585aef9
803	1	inde	ˈinde	n	closure	1	f	vulgar	5191c10408df30b24ef96142042767c71a4602fc
804	1	indihwe	iˈⁿdihwe	adj	greedy	1	t	vulgar	7e0715ca3ca22bbbdd09eafcf11e7599bbe568e4
805	1	indo	ˈindo	n	teenager; adolescent	2	f	vulgar	a03995ca9ac9fe2de13c79d20d6db9e03faed49f
806	1	indu	ˈindu	v	pave	1	f	vulgar	69e0b6672d4b7562a434f50feabc66af167a77a9
807	1	inelp	ˈinelp	adj	friendly	1	t	vulgar	c21517d057e7ab9c771d7188c149091370d51c37
808	1	ing	iᵑg	n	second (time)	1	f	vulgar	27f6d04bfb6163c88e6aa97c16c6947517012669
809	1	ingad	ˈiᵑgad	n	filter	1	f	vulgar	6992ebe7b4c528d98009678216ced0f72d38294f
810	1	ingaltsa	inˈgalʦa	v	relate; correlate; refer	3	f	vulgar	08c8e06bbdf45dfe7a2b5fe19eea46c02b7bd25e
811	1	ingaltsak	inˈgalʦak	n	relationship	1	t	vulgar	2caf4426c2451b3f10d0d395f4199819654b49b4
812	1	ingol	ˈiᵑgol	adj	urban	1	t	vulgar	ce6650da8d3cf696adee4c0d54c714fc744bf4da
813	1	ingudyutn	iˈᵑgudjutn	v	smile	1	f	vulgar	64a69e9fe364c05163462e660570616b9d70f9fa
814	1	inhals	ˈinhals	n	prophet	1	f	vulgar	547e01017b0a3da9745df001aba5d8db0570a63b
815	1	inhungo	inˈhuᵑgo	n	divorce	1	f	vulgar	5f1d769de22bbcfb08803157cec1fc4a8e43ca53
816	1	innel	ˈinnel	n	message; letter (written document)	2	f	vulgar	a15d8007758c1fe733dbdd30f2611129c7396eb0
817	1	ins	ins	n	detail	1	f	vulgar	9d68057c7f50f937600f9de8c828eb24cf13844e
818	1	inulkoti	ˌinulˈkoti	adj	reasonable	1	t	vulgar	db9a6bd61fee661f580cba24930d78f9557ad307
819	1	inw	inw	n	combat	1	f	vulgar	91f7e25104da230f74e80cba46387b944faac3d0
820	1	inya	ˈinja	n	awe	1	f	vulgar	fa013b1d57298454b3bd8043e5baa37cb8856d98
821	1	ipne	ˈipne	num	seven	1	f	vulgar	4e7be259ec5481b0128dbce9c69f2b61e94c43fd
822	1	is	is	v	hold; grip; clutch	3	f	vulgar	7ba131ac189766b89b59997de69d07b0f2f0392a
823	1	isk	isk	prep	under; below	2	f	vulgar	12f1ec14ceb8f28dc8a82f0d85aba13bf53dfc4f
824	1	isolle	iˈsolle	v	write; draw	2	f	vulgar	e5913482e8a8bb1c299192f6c38e52c210241083
825	1	isollek	iˈsollek	n	drawing	1	t	vulgar	5d61f2c3c80cc3a990665d5d294295db118169bc
826	1	isollelch	iˈsollelʧ	n	author; writer	2	t	vulgar	439bb6a830cd7a8408ea9b5791633f9cc2aaaf1f
827	1	ist	ist	interj	welcome	1	f	vulgar	31565efa921f801eafd1db56ba49c301226417c1
828	1	iswitkho	iˈswitxo	n	servant; waiter	2	f	vulgar	a22fcc597ed517c320f03a7b9671309c05460447
829	1	iti	ˈiti	v	spell	1	f	vulgar	45477567d554390c93a4189a0a73ac69b0c055d9
830	1	itik	ˈitik	n	spelling	1	t	vulgar	188eca3d989ea59e882401e07c69500d1fdc28b9
831	1	itols	ˈitols	n	bicycle	1	f	vulgar	fc209eb2fc782e8b79a4d411c0b77d771a262e71
832	1	its	iʦ	adv	however	1	f	vulgar	42731963fa67a74c0e0ecb1550406bd569f7a962
833	1	itsodyi	iˈʦodji	adj	golden	1	t	vulgar	64ed8048bbd2cc97741de76fdbc288c262d12f23
834	1	itsoksu	iˈʦoksu	adj	evident	1	t	vulgar	089fdb469bc99bac952e7e261b970541048fc15f
835	1	itsond	ˈiʦoⁿd	adj	local	1	f	vulgar	8eb6ba1ae91b6e94fd027a1b1c7cd49bc4ab7481
836	1	itsonhal	iˈʦonhal	n	adult	1	f	vulgar	60cdeb22fb98b8b93fe56e3cb6d73f8affacc24e
837	1	itu	ˈitu	n	harmony	1	f	vulgar	6aa823574fb04313af164b3d12e7b7d060e9cf97
838	1	ityo	ˈitjo	adv	yet	1	f	vulgar	b4c2af1db19e8e34b26fbcb4f612bf73ce11b241
839	1	iutbe	iˈutbe	adj	heavy	1	t	vulgar	c36966d326310a3b016ab38ec6f6c767a2754652
840	1	iwch	iwʧ	n	blood; race; ethnicity	3	f	vulgar	27c56865a17bc586c9d4e957070da923fcceb10e
841	1	iwchots	ˈiwʧoʦ	v	bleed	1	t	vulgar	1e61ae018b05ac0fe658dd79235866615b5cc1dc
842	1	iwitsung	iˈwiʦuᵑg	adj	confident	1	t	vulgar	f9f3e4cddeb201cd34834b9656a7a5d2cb014a25
843	1	iwpull	ˈiwpull	n	east	1	f	vulgar	e42c01f9560767daa74dbaae75301dea339bb24f
844	1	iws	iws	n	science	1	f	vulgar	c295ef6954c8bed0bd5283a9718804dfa4b66bd0
845	1	iws ild	iws ild	n	geography	1	t	vulgar	d440ef4fced8fd5848f5bcf3aa6102b34bcb2c11
846	1	iws kich	iws kiʧ	n	astronomy	1	t	vulgar	593c3b7d188e8f0dad5c96e3d67a708ca0f13e16
847	1	iws kitchis	iws ˈkitʧis	n	psychology	1	t	vulgar	9b2f87879dba92771e51222f68151f3c17b70e1c
848	1	iws kitchisulch	iws kitˈʧisulʧ	n	psychologist	1	t	vulgar	37c3fc08227a77e60ac6a28e87943aa7b1bf17f8
849	1	iwsulch	ˈiwsulʧ	n	scientist	1	t	vulgar	47a736ee28ba9e9b236979e9fa1f25cb4563b3a8
850	1	iwts	iwʦ	n	ass	1	f	vulgar	ea891ec2c21e8276c707b7b3879f6f53084543d7
851	1	iwull	ˈiwull	adj	dirty	1	t	vulgar	4e9c14d71676c9a74572dcfd5361c964095179e1
852	1	iyatinyo	ˌijaˈtinjo	adj	sexual	1	t	vulgar	1703df4c5e7056670677f1d30f5af8c404bd6ad0
853	1	iyatinyo kilp	ˌijaˈtinjo kilp	n	homosexual	1	t	vulgar	6433a6ebb26a7c02b11c6e4aa3d6f970852a17ed
854	1	iyatse	iˈjaʦe	adj	young	1	t	vulgar	0942098b2201ee8c9b88b700024350499086f1bc
855	1	iyist	ˈijist	adj	painful	1	t	vulgar	b7d57a8df6130603463ae12263c4610e1c36211e
856	1	iyuch	ˈijuʧ	adj	proud	1	t	vulgar	d9f5929d190d71e18619107dcbad4f4a716bc11f
857	1	iyukinchak	ˌijuˈkinʧak	adj	expensive	1	t	vulgar	b92e96ac35d79d704f22bb4bf92f69507c7a295e
858	1	ka	ka	prep	by (agent performing an action); by (author or creator)	2	f	vulgar	014363f1977af6a9911b02e32207d629b9d01e51
859	1	ka	ka	pron	him; it (m.)	2	f	vulgar	37245e637dfd4a9eee7a9b680274f082ad1c6133
860	1	ka	ka	det	her	1	f	vulgar	5a0cd2d871346a08c2836f4f44180839919659e5
861	1	kab	kab	n	offer	1	f	vulgar	0d0fcd62ff62e9f3447313bbcaa947654d704175
862	1	kabi	ˈkabi	v	float; skim	2	f	vulgar	9490396456ff8ca02fd4384c2ec6bb7bf627f8c0
863	1	kabipe	kaˈbipe	v	affiliate	1	f	vulgar	1e4723edd0bef53f4816d97e623aa3ea0422bd8d
864	1	kabli	ˈkabli	v	bounce	1	f	vulgar	1a0e5f72065fa27e07fbfbcecf660a42a9892133
865	1	kablo	ˈkablo	n	archipelago	1	f	vulgar	55614c7a809ce8f26b38046fc9d7329f556525f8
866	1	kabots	ˈkaboʦ	v	offer	1	t	vulgar	ca69b6f48f782cd0e54b666bf22d796b48feb911
867	1	kachsi	ˈkaʧsi	n	shoulder	1	f	vulgar	85dd9b10ea77bc85b68b69c03fda56bf9190d66d
868	1	kachsiwsi	kaʧˈsiwsi	v	reap; plow	2	f	vulgar	e84f10bf4b4838a79ee39e71683858d15e289eaf
869	1	kachtolo	kaʧˈtolo	v	nominate	1	f	vulgar	eb7eb469913fdf19632822e5bc1a1371175e7096
870	1	kad	kad	v	taste	1	f	vulgar	26b305c4ff9b4569ebd3cb6743b35c8dd8b87678
871	1	kadye	ˈkadje	n	banner	1	f	vulgar	c80b13edb2cdf1bd4a254b41cf8aaee1f06c98f8
872	1	kagch	kagʧ	n	muscle	1	f	vulgar	a016b3eda5d12364a1cf8ae5becd1bd9485bb89d
873	1	kagho	ˈkagho	n	surgery	1	f	vulgar	c9c42a6087cf03bf6cf53225eae325e448cb7734
874	1	kagobn	ˈkagobn	adj	stubborn	1	f	vulgar	89bffc5568d610df9c4491dd42ebc14d954a493a
875	1	kahawe	kaˈhawe	v	graze (feed on)	1	f	vulgar	fe44d8e1e9e3e31413dc46a4ea405ff56c374a1d
876	1	kahbo	ˈkahbo	n	tongue; language; dialect	3	f	vulgar	297653648cc428e685a9a396b884b8075d1e56cc
877	1	kahews	ˈkahews	v	prevent	1	f	vulgar	108093eb62efd88babb1df5dff046718c2dac6b8
878	1	kahu	ˈkahu	n	devil	1	f	vulgar	2da1e7810e5f407bef1b82b85ff068410e9e0723
879	1	kahwi	ˈkahwi	n	shirt; blouse; top (clothing)	3	f	vulgar	a8123f1768e1a27bde18f35cdff3f018db86db64
880	1	kahwo	ˈkahwo	adj	rude; crude; vulgar	3	f	vulgar	f9ca1d456d6100c1a74665de65e1084afc37b311
881	1	kak	kak	n	student	1	f	vulgar	db9b7a4563d5407b91aaddd3d8b635ee3a71a600
882	1	kakatn	ˈkakatn	n	spice	1	f	vulgar	577d971ab90cc5099f0074e45e417fd871900382
883	1	kakh	kax	v	mumble	1	f	vulgar	cf3bcff9a3a5c103a67afbd9df7586f282f93659
884	1	kakha	ˈkaxa	n	rubble; debris	2	f	vulgar	577c4c3d98da49095a5c18dba23fc5c6bf13433a
885	1	kakhilt	ˈkaxilt	n	fruit; seed; grain; cereal	4	f	vulgar	aa162c1bd059f774a22a1785038012b2577e7082
886	1	kakhke	ˈkaxke	v	separate; divide; isolate; segregate	4	f	vulgar	07ab5d63a5d4efef08dc9b018d978475fcc6ec06
887	1	kakhkopkhals	kaxˈkopxals	v	laugh; chuckle; giggle	3	f	vulgar	fd16ffbdebbd3695d447835296da665fc8658fe5
888	1	kakhkopkhals	kaxˈkopxals	n	laugh	1	t	vulgar	460eb7227f22710d5fca177683a025fc1cd9c2bf
889	1	kakhsua	kaxˈsua	n	bead	1	f	vulgar	4c10449d11c4ce22eef0eeeef7eb0a65ce32d802
890	1	kald	kald	n	sister	1	f	vulgar	530ca286e344b6f936e60a7d13e966662ea57d6e
891	1	kalkh	kalx	v	turn on	1	f	vulgar	ea03c84bba6953ee291241fc61c4ee4af4aac5fa
892	1	kall	kall	n	film	1	f	vulgar	0745297cf528008b1cf4233327ea5dca8bd02c08
893	1	kalp	kalp	n	trivia	1	f	vulgar	038b25086136261e85890cd1740197f5924e1847
894	1	kalt	kalt	v	discover	1	f	vulgar	426bdc1978e727586e4d186882bb41b9252cd90a
895	1	kamb	kaᵐb	v	work (be employed); work (toil)	2	f	vulgar	1cc9084b39c0e736483fc580d55fac9315fe532c
896	1	kamb	kaᵐb	n	work	1	t	vulgar	2ba3e3d676ecfefa7db115974e5996da2c0d2c24
897	1	kanall	ˈkanall	v	build; construct; erect; produce (manufacture)	4	f	vulgar	c1bbe551ec71fae97c2c8d89811454a6b592c756
898	1	kanallik	kaˈnallik	n	product (item made)	1	t	vulgar	f8a328a24e1af3c7bd9032589b65918347ac2080
899	1	kanallik	kaˈnallik	n	building	1	t	vulgar	22f1f7e8aa906ac73da057b29f1385b454900402
900	1	kand	kaⁿd	v	burn; cook (heat food); simmer	3	f	vulgar	72a0790baed8cc11d85c8a8d2d13d7442eb9ed43
901	1	kandi	ˈkandi	v	hover	1	f	vulgar	3248c0a708bc828448e028f6deed3dc6a43fb1c9
902	1	kang	kaᵑg	det	most	1	f	vulgar	f9d38113cde1e78993e96add8f613d97d0833cbc
903	1	kankh	kanx	pron	she; it (f.)	2	f	vulgar	867d0f7038653f0af582dfa5937b065fad222289
904	1	kanpohas	kanˈpohas	v	grow; evolve; flourish	3	f	vulgar	e3277128a06f5e59620a925d174456e503c251d9
905	1	kanu	ˈkanu	adv	also; as well	2	f	vulgar	e733aef953f4d0733e1ff3f98016648929645b79
906	1	kanw	kanw	n	pig; pork	2	f	vulgar	9cc31a0b54b3efe724d498b4b2d402feb565deff
907	1	kanyoko	kaˈnjoko	n	canal; trench	2	f	vulgar	f5c6fd10f4b50998d98eb7ecbc9a2a6ee4dc2197
908	1	kapki	ˈkapki	v	exaggerate	1	f	vulgar	ac798b624202f03b6d3f268d91563ec7850018a3
909	1	kas	kas	n	crew	1	f	vulgar	488aa8f20e635d705c00428846db72ed9dd3b875
910	1	kasek	ˈkasek	n	dwarf	1	f	vulgar	89ac0d5befec36997f874d3422a331a497697fd6
911	1	kask	kask	n	raid	1	f	vulgar	0fe9fea0c386d80aca3b93d8db1e00c9353f7cea
912	1	kata	ˈkata	n	tag	1	f	vulgar	6dbcecfbbb79579bcf79c101f49eb31dc996f94a
913	1	katcho	ˈkatʧo	pron	nothing	1	f	vulgar	b271611783c46153c511f0a5eca8fcd5ac3849b3
914	1	kates	ˈkates	adj	scarce	1	f	vulgar	6a3cf80587e7db3bd6149ecd54b86f9ca0fb6456
915	1	kati	ˈkati	n	husband	1	f	vulgar	ece392f5c545c58271be5f174f633e2d6dc27363
916	1	katka	ˈkatka	n	survey	1	f	vulgar	7722a2ce5c3c62967ef0a3de70915e42d066d955
917	1	katkankh	ˈkatkanx	v	favor	1	f	vulgar	03f5c940594eb6b2207bd44d64f92dc989059a32
918	1	katn	katn	v	release; let go; let out; dismiss	4	f	vulgar	e3c48777ef39f8884c6a8851895eaaeb985f682b
919	1	kats	kaʦ	n	steam	1	f	vulgar	491a030912a81807a015300bfe7fe31536fbe273
920	1	katsle	ˈkaʦle	v	show off	1	f	vulgar	1f2e6dd1233de60fb27e06210de75c8ef46f901f
921	1	kawch	kawʧ	n	offspring	1	f	vulgar	d1b12f0c195ccf84f3e83efbec499a3509cea8a4
922	1	kawo	ˈkawo	adv	why	1	f	vulgar	5f3663835d5880df1e4677286bf5e83fe6678d1b
923	1	kawts	kawʦ	v	cheer	1	f	vulgar	a5b88d4feb5481af7f6ac39c813d1005ae1ac25b
924	1	kawu	ˈkawu	adj	absent	1	f	vulgar	a5967ac74aac6071e566fbc829bc0930a0e531d6
925	1	kayk	kajk	n	bow (weapon)	1	f	vulgar	2869d5690a3e25044427b2e495c4efc5bc3aab1a
926	1	kayl	kajl	n	knot	1	f	vulgar	8a7d0f571d12bd6c939936a14ea26e5d41fcd979
927	1	kayli	ˈkajli	n	metro	1	f	vulgar	6035e35e6481dfed995aaa2defdba939f4e2639e
928	1	kaylu	ˈkajlu	n	organ	1	f	vulgar	a34fbb7cddb3e64a9a1dbe47ce3d4de00a7f1ad0
929	1	kayt	kajt	v	try (attempt); attempt	2	f	vulgar	e7b3cce69fd0603628801baf75a3631aa954c47b
930	1	kayta	ˈkajta	v	comply; conform	2	f	vulgar	7e053167af83b3b13535096d033ffa133183ae66
931	1	kayte	ˈkajte	n	footpath; sidewalk	2	f	vulgar	69471aa4227c44bf793979510b26612f3b0ad929
932	1	ke	ke	conj	that	1	f	vulgar	05ecc3d655175b450606eac70b8b74c87efe770e
933	1	keba	ˈkeba	n	sling	1	f	vulgar	f094cd46b6eeaf32a98325de6e61ee59abacee2b
934	1	kebang	ˈkebaᵑg	v	complement	1	f	vulgar	a0dd78239ebdbd156b69173c82657aad19dc7138
935	1	kebn	kebn	adj	successful	1	f	vulgar	4a0eae4fb85e137f79f4170d97548de7417ce1f5
936	1	kech	keʧ	n	vegetable	1	f	vulgar	d70f98411f7f3bceecac4a184f8caa00069546ca
937	1	kechsa	ˈkeʧsa	v	revise; amend	2	f	vulgar	3525b78a82a0ec77c9a920c8e906d326c6959084
938	1	kechuk	ˈkeʧuk	n	grocer	1	t	vulgar	9fb42c33ce369ac3c45ebe0a9bc0c6f3b5a4900d
939	1	ked	ked	n	reward; award; prize; medal; trophy; souvenir	6	f	vulgar	4baeebcbcd6592ffe260630d6a884cb0d20097f3
940	1	kedn	kedn	v	attack	1	f	vulgar	605196fa5aed7bece0aca146b4d0b44633795de3
941	1	kedye	ˈkedje	v	thrust	1	f	vulgar	f7edc4ed1618a7a811eeb34fa1412dc6fa769412
942	1	keg	keg	adj	single	1	f	vulgar	8c5303502c05d3e186b392a87bd4dcc643bd22d4
943	1	kegch	kegʧ	n	sign	1	f	vulgar	afdc2035a1a1e14bedf71127dee65de0d91d3672
944	1	kegdowpu	kegˈdowpu	n	skeleton; hull; carcass	3	f	vulgar	7c1fd326c4ba618925c6d6e063417c52aac14799
945	1	kehiwch	ˈkehiwʧ	n	person	1	f	vulgar	58427d80606d26d9926259970be1f233431843c8
946	1	kehiwchuyt	keˈhiwʧujt	adj	personal	1	t	vulgar	9466844ac60ec71edd1f1b4f15a813f91abc1526
947	1	kehwo	ˈkehwo	n	wire	1	f	vulgar	0d45787a0f1fbe75a473522436499c8c5c32a328
948	1	kek	kek	adj	last (only remaining)	1	f	vulgar	f0d3c416926fd0613fc04226c361659125c38295
949	1	kekh	kex	v	deteriorate	1	f	vulgar	5bc4543f10a5ea86685d9d90451c7bfcfb92687c
950	1	kekhi	ˈkexi	n	apartment	1	f	vulgar	1c375c84ec731ee1ecd6b41a1d83b0d81f0e63d9
951	1	kekhso	ˈkexso	n	square; cube	2	f	vulgar	bb6649814bb5a9296ad671b4225068076595e192
952	1	kekhu	ˈkekhu	v	vibrate; shiver	2	f	vulgar	7c253ef4f518913051db6dc4ecfb68386cf882a1
953	1	kekhult	ˈkexult	n	mammal	1	f	vulgar	8c683cc67041e3bd73fe608523e64d315a84d8f1
954	1	keksi	ˈkeksi	n	cement	1	f	vulgar	2bd13bc23794ba80b77db2ea64c3834d6e09cbae
955	1	kel	kel	n	revolution	1	f	vulgar	e4f0c3e7fddb1175b3d5b1ee10080f232556f6c5
956	1	kelb	kelb	adj	strong; tough; sturdy; robust	4	f	vulgar	b3aee66b3e04fec510de619f1e1eadcee34f81c0
957	1	kelch	kelʧ	v	gasp; pant	2	f	vulgar	ff7bc349cd5e0ded8bf59cea10f93dd1a54733c5
958	1	keld	keld	n	sound	1	f	vulgar	2fbd3c61fdedaf1a559bb958cedaeb48e4e6e17e
959	1	kelho	ˈkelho	v	exercise; train	2	f	vulgar	e71c85cfd0f8f306f676b71b37dda713de653a53
960	1	kell	kell	n	parcel; package; bundle	3	f	vulgar	0c9779f930c04ab6ff71328ebd482160779f4081
961	1	kelt	kelt	n	sap; glue; paste; cement	4	f	vulgar	1b45ee1de3ca83db23c564596dbc38d16d0fe7cc
962	1	kelts	kelʦ	v	aim	1	f	vulgar	889ebbe4aa04cd87852a75f50548261b47b9bd65
963	1	keltse	ˈkelʦe	v	tread; step on	2	f	vulgar	48082912525f438fd332a544aa1f4cf611e662b7
964	1	kenchok	ˈkenʧok	v	defecate	1	f	vulgar	306e646b602e62802b5099a99df199c12f33e1e0
965	1	kend	keⁿd	adj	significant	1	f	vulgar	56722dba6e22083861755262a09a16c96f794616
966	1	keng	keᵑg	v	secure	1	f	vulgar	bbe4ade178904d9b5a1e7bf1ff836ff62d15f457
967	1	kengik	ˈkeᵑgik	n	insurance	1	t	vulgar	bb391cd5f5f8abb2a7ac184d22153e4836e6f307
968	1	kenkh	kenx	n	battle	1	f	vulgar	36c5b514e075ec7dbaaf240f74377cbeaeef93b9
969	1	kennest	ˈkennest	n	ghost; spirit	2	f	vulgar	b34bbb9eddaa7765bc28c0ffb1e870f46e175ed9
970	1	kenw	kenw	n	reversal	1	f	vulgar	09e1f372bf98ecd41ae5ed0cf5d03ea0bd0de6c2
971	1	kenwots	ˈkenwoʦ	v	reverse	1	t	vulgar	7ed45a581710b7e0ed57cbb3c9c9897e452d3d24
972	1	kenya	ˈkenja	v	hit; beat (strike); punch; slap	4	f	vulgar	62cc288fa5a9f395b0d257f88a8ac7d66bad5d74
973	1	keo	ˈkeo	n	fuel	1	f	vulgar	6f4e9be1fd457b57741c31638e91eb321fefaf37
974	1	kepkats	ˈkepkaʦ	v	crunch	1	f	vulgar	a4829517bb307a9d00c40c2c77fb6d3c951a89f1
975	1	kes	kes	adj	common; normal; regular	3	f	vulgar	fcfa049d4bb0fa505f71f0752c3417cb8974cc11
976	1	ketalkh	ˈketalx	v	assault	1	f	vulgar	aac199afd509c884f5af025ded7792181c8204f0
977	1	ketda	ˈketda	v	devise; come up with	2	f	vulgar	eea23ef543cffff0d8423c79bb4c2ccd05d8ca23
978	1	ketn	ketn	adv	now	1	f	vulgar	192efd7d69c95f2e6191d296303e0a23b40a47f6
979	1	kets	keʦ	v	lead	1	f	vulgar	80a47669b42a86fec2e5431c95ffaa9549f3c532
980	1	ketya	ˈketja	n	fire	1	f	vulgar	ae82d1140dfdc0ea22036973afaa5cfc7c6776da
981	1	kewa	ˈkewa	v	travel	1	f	vulgar	32ad12b28f5ec73f0d20c6da4428b83169410cb4
982	1	kewalch	ˈkewalʧ	n	tourist	1	t	vulgar	7e99983e6b39e01f0634c6c0e96813283e927f96
983	1	kewch	kewʧ	n	handcuff	1	f	vulgar	0e9602621092cf7029c7088c513a2689c483861a
984	1	kewpa	ˈkewpa	n	citadel	1	f	vulgar	d872612294e52bbe9ed4c908f20bdadc0aded9a0
985	1	kews	kews	v	save (put aside); rescue	2	f	vulgar	7d78b2dbf1a2f0134022e6718ae86e1257615b2d
986	1	kewts	kewʦ	n	puddle	1	f	vulgar	7aa44ad541c598d07903aa7e2d89a2fd25e3c982
987	1	keygo	ˈkejgo	adj	manual	1	f	vulgar	a2b0619c818a9ff394b0c095cb248c0db6462e97
988	1	keyling	ˈkejliᵑg	v	surpass	1	f	vulgar	bcdcea74d9fd9c71721bc41aa081009e0fb83623
989	1	kha	xa	adj	great (excellent); awesome	2	f	vulgar	8bc14ed7eab99df79cc94cea6539656259998ad5
990	1	khab	xab	n	chaos	1	f	vulgar	a58a8043c7f1b7d2543037a32329e1e3d755b11f
991	1	khabbo	ˈxabbo	v	depend; rely on	2	f	vulgar	3c5ef568d112426e0b20ccb0bdacc7258e317011
992	1	khablodi	xaˈblodi	n	market	1	f	vulgar	56d430fbf523a9663ccdf3fccd738d3323f46d87
993	1	khahoch	ˈxahoʧ	n	venom	1	f	vulgar	2803138d606f32dcf3a0be9493da84167d01b38a
994	1	khahu	ˈxahu	n	rat	1	f	vulgar	32df20caa54e99337651719d19e38eec4b329e70
995	1	khak	xak	n	letter (written document)	1	f	vulgar	182c9e89f5be73bf71d94234d2590150c207800e
996	1	khakh	xax	n	wood; pole; stick; beam	4	f	vulgar	3cd61b51278e006565fe47a592c38f609d478376
997	1	khal	xal	n	axe	1	f	vulgar	5928e99eec6c150bd6039b539de7f369a3d4db60
998	1	khala	ˈxala	n	apron	1	f	vulgar	e586c81268ca7228149c71d8108480d63453b261
999	1	khalb	xalb	n	therapy; remedy	2	f	vulgar	0bf8a93d8a9aef981bb624ae4888a971a290f4ba
1000	1	khalcho	ˈxalʧo	n	river; stream; creek	3	f	vulgar	d717fdc69b858514d9e5b6c93b465a52044a707c
1001	1	khalcho hebeksi	ˈxalʧo heˈbeksi	n	glacier	1	t	vulgar	def79f12067d77c35860559a57d87d17876253e0
1002	1	khalkh	xalx	v	avert	1	f	vulgar	51f382173e07f05508b3132900c6025647e98299
1003	1	khall	xall	v	arrive	1	f	vulgar	8e43bbb5964feff20d01d8bcd457c5eee864d990
1004	1	khanbo	ˈxanbo	n	strawberry	1	f	vulgar	1d07ccf68777e2394c0b4a91d9c1ebbc874b8eb2
1005	1	khanga	ˈxanga	n	human	1	f	vulgar	7705582bf6e6f107d596c68c82e44411d0a3ca62
1006	1	khankh	xanx	adj	easy	1	f	vulgar	e3c83426c46bd037fe3297bc10f314050c6b7a75
1007	1	khanope	xaˈnope	n	dragon	1	f	vulgar	820cff0964fc981b208ac799bb70ef14ccc59fc5
1008	1	khans	xans	v	remember; recognize	2	f	vulgar	6b4a4317b2983b7859d67c713d9c8c909858cd0c
1009	1	khanw	xanw	n	frame; hull	2	f	vulgar	04019c9748c929f860ce3e87d07c36af09061247
1010	1	khas	xas	n	state (province; country)	1	f	vulgar	74825e6667cc8740a2efb254de45c5edbc1a9d2b
1011	1	khatni	ˈxatni	n	thief	1	f	vulgar	a223008af093e813caf0b400f7ce1ea1fb68da9c
1012	1	khatnu	ˈxatnu	v	elaborate	1	f	vulgar	098f9e4fa3f214b802aaf0c01afeff508ac7b6fa
1013	1	khats	xaʦ	n	saddle	1	f	vulgar	573fdd2c483ba43390845947193e45bbf4d5076a
1014	1	khawch	xawʧ	n	calendar; schedule	2	f	vulgar	7084af329fefe42d9c007b61be0e3152e048def7
1015	1	khawts	xawʦ	v	set	1	f	vulgar	4aef016314ba006d1db811f90ad86346bf515065
1016	1	khaynu	ˈxajnu	n	marathon	1	f	vulgar	8f6573183dfa319b522ecd691f7fa4563c2a74c0
1017	1	khayt	xajt	adj	exotic	1	f	vulgar	99c024748baf6f425d12bb3e3d1cbe5b1b187705
1018	1	khe	xe	prep	like	1	f	vulgar	57c74b938783424b7641a3f789617b9426a3c66f
1019	1	khebupkuyt	xeˈbupkujt	n	wit	1	f	vulgar	1d2cc054f59b5afb3d91c1bf7c137112e8298d5e
1020	1	khech	xeʧ	n	cork; plug	2	f	vulgar	80b2167d6cd1b92a715ff151a4ebc5c81732b0df
1021	1	khedn	xedn	v	spread	1	f	vulgar	ec73fd879ed4927295904799565b2cacfca642d6
1022	1	khegya	ˈxegja	v	foster; adopt	2	f	vulgar	8fba6f786e1d089bfd3aaa070fa9c184d3d27b6e
1023	1	khek	xek	n	crab	1	f	vulgar	e0140989d0e18efcefe178d1307bba410be86542
1024	1	khel	xel	n	version	1	f	vulgar	e47f476fe733d2211ea2727700d093c79c5c3bda
1025	1	khelka	ˈxelka	n	room (of house)	1	f	vulgar	bfe3016ba226fc74a14dd4ebb4539f4981dc83d8
1026	1	khelkh	xelx	adj	sober	1	f	vulgar	8f88eb8a1bdd45ebf6c5bb9d6d3755ac884c6e91
1027	1	khels	xels	n	series	1	f	vulgar	b2721b0ea12002f66ad95844270ff556f91aa2ef
1028	1	kheltsi	ˈxelʦi	n	pillow; breast (slang)	2	f	vulgar	ffa29952131e8b1f60bdcfc3a4d680128545de84
1029	1	khemb	xeᵐb	n	agriculture	1	f	vulgar	5b6dd6b859dfae696f01d05c40e5de37972ae014
1030	1	khend	xeⁿd	n	land; country (rural area)	2	f	vulgar	9a4058e39af97d855fc25fd6e3a571915926f2f5
1031	1	khenkh	xenx	adj	fine (okay)	1	f	vulgar	f9dd4f1bd65f1aa691d564de9fb4063348c51949
1032	1	khens	xens	n	lettuce	1	f	vulgar	ddcdb7f4034e439acb86022689b6c6dc95c2626b
1033	1	khenw	xenw	n	medium	1	f	vulgar	7424402a7e67f127fbaa6e174e91cbf4c5f52f47
1034	1	khenwans	ˈxenwans	adj	distant	1	f	vulgar	e8ead4b5b51c459f832bd639608f04b772ba092c
1035	1	khepins	ˈxepins	n	bench	1	f	vulgar	30842d2a7b48e827dd7fb86eccd65f93fe3be20e
1036	1	khepwu	ˈxepwu	v	contain; include; involve; entail; incorporate	5	f	vulgar	a9ae97c60c8a0a7e54c8b2326725513e0d9fedbd
1037	1	khepwulch	ˈxepwulʧ	n	container	1	t	vulgar	61fc48fc17119afe36c88caf17cd5455bf32b498
1038	1	khepyils	ˈxepjils	adj	live	1	f	vulgar	f5b58a854cf54231cf04dfc2fcdf25dfe78f5634
1039	1	khes	xes	v	express	1	f	vulgar	a6d3bca8328ece9d322048dd382e2da13d524eb1
1040	1	khesk	xesk	adj	formal	1	f	vulgar	328c54b20ac2d4952197f55e08f41d1ee03e2f38
1041	1	khest	xest	v	explain; discuss	2	f	vulgar	d7de3efb18711fd2479f29a64fe0ffdd8de6f067
1042	1	khete	ˈxete	v	sell	1	f	vulgar	3e2b0d3f5e25bbfedd7ec2e542ad22da373d2ca9
1043	1	khete	ˈxete	n	sale	1	t	vulgar	859aebb8bfe22cf35fd36b2b2e3ad22ca7b45376
1044	1	khetelch	ˈxetelʧ	n	vendor	1	t	vulgar	ef82ae8cbd97c859d9d0e381ee9df70a9afff9fb
1045	1	khets	xeʦ	adv	so; very; really; quite; rather	5	f	vulgar	ef55d79d4214bd7b35842142a20e73eb2fa50bd9
1046	1	khewch	xewʧ	adv	somewhat; fairly; pretty; quite	4	f	vulgar	7186af23ab70d1131fe6b8d52344f3cdabcce055
1047	1	khewenyul	xeˈwenjul	v	refine	1	f	vulgar	e895ad3c4516bd9128e992b22d0b76e349928641
1048	1	khews	xews	adj	jealous	1	f	vulgar	414e10a01fdef1b5a1ef1b99254344c59acabf0c
1049	1	kheyk	xejk	det	several	1	f	vulgar	14b333035cf979eadd9a510b5fe6bbdbde204c6a
1050	1	kheyl	xejl	v	accept	1	f	vulgar	2f2122cdbbc41bd74e32f2e1756e65f3ea0c13ba
1051	1	kheytu	ˈxejtu	n	squirrel	1	f	vulgar	dbc38739004dfacb6a87e761911168a30fad5920
1052	1	khi	xi	adv	up	1	f	vulgar	c5b6fe2ed209558d18ecfff88dc26a99d6341c78
1053	1	khi	xi	prep	up	1	t	vulgar	a9eefcd7feaedbd171830134a34e10840bc62c8b
1054	1	khibn	xibn	n	number	1	f	vulgar	f283229af7565c5cef28eb241359952f6109c171
1055	1	khich	xiʧ	n	prince	1	f	vulgar	39cb70eb1e5fa46208420aa88cb7a6334c4721bd
1056	1	khicho	ˈxiʧo	n	dew	1	f	vulgar	127822b8d422d117aa5f8b3a4a2090cd01906bea
1057	1	khid	xid	v	skid	1	f	vulgar	0415f85abc06c123418783907080fb01cb089b60
1058	1	khidyu	ˈxidju	v	upset; disrupt	2	f	vulgar	93d5b4241e9bcc1085cfcdab0dc40992d4df71a1
1059	1	khig	xig	n	tin	1	f	vulgar	b386f7332f09013b4dabcf66bea16ced4e423cea
1060	1	khihbi	ˈxihbi	n	plaque	1	f	vulgar	162188628c25cbdc677c4d3b55ccb114743e1acd
1061	1	khihlu	ˈxihlu	adj	lethal; fatal	2	f	vulgar	b647d4f306f1164388ae10fdc4e4142b7e136b5b
1062	1	khiholt	ˈxiholt	n	window; view; opinion	3	f	vulgar	b38ef1abcc63461d86c7f3a80bbdc2f6ebe6f03a
1063	1	khik	xik	v	leave (let remain); let	2	f	vulgar	f80c075e69a3adcdfafd2b38f3fb197b5e633117
1064	1	khikh	xix	n	alcohol	1	f	vulgar	bfe7c4925a8d326013b58c51c39191846ed425a7
1065	1	khiknawch	ˈxiknawʧ	n	house; tribe	2	f	vulgar	347de098533090545a7d3e810a21bdc265878554
1066	1	khiknawch chukh	ˈxiknawʧ ʧux	n	court (of law)	1	t	vulgar	77b183fc3401fc7ef3745347178dc88467ae2809
1067	1	khiknawch hepi	ˈxiknawʧ ˈhepi	n	brothel	1	t	vulgar	7c9b0702af28bfc69864b046bcf426a9e8dfc72a
1068	1	khiknawchedya	ˌxiknawˈʧedja	n	mansion	1	t	vulgar	3fbb25ff1d3af847758a542a5f39a874fe8e3933
1069	1	khilch	xilʧ	n	fossil	1	f	vulgar	36786984e84b4015d6b7ddae5b483e87eb33584a
1070	1	khild	xild	v	bring; fetch; deliver; carry; deposit; transfer	6	f	vulgar	588c3fc2ba5dd1401ac0a85ced902fac9230d558
1071	1	khilko	ˈxilko	n	well; reservoir	2	f	vulgar	7c0235d25841f2e3626ba0627a2b1a07b4fbac24
1072	1	khill	xill	n	company	1	f	vulgar	c76afe9ac5d40e0006dc7d9e7bcf2ec2a072d271
1073	1	khillots	ˈxilloʦ	v	accompany	1	t	vulgar	f521717754430ad4b8dd60547c60eebcfb6c7091
1074	1	khilp	xilp	v	rape	1	f	vulgar	ed81b88f694b974968ab6e2fb28f7521e11fec80
1075	1	khilt	xilt	v	circulate	1	f	vulgar	ea09b1c3ff1811917460db0b7a25ab9c3eb17f57
1076	1	khilts	xilʦ	n	fear	1	f	vulgar	87fbb6c501cb7e4408eae12073feacc277076b69
1077	1	khiltsid	ˈxilʦid	v	oppress	1	f	vulgar	38c76e5adf56e36d7ef739e1a40821d9568a9990
1078	1	khimb	xiᵐb	n	score	1	f	vulgar	7532cc80bd8a453aeff85bea027142cbe6a9a372
1079	1	khind	xiⁿd	n	berry; bean	2	f	vulgar	b666c125e5a6aafec81c907d6c1944041b502a7a
1080	1	khinhakh	ˈxinhax	n	trauma	1	f	vulgar	556ee7f290b0b27c5e64aebd2a7f9beb6453a766
1081	1	khinkh	xinx	v	punish; torture; violate	3	f	vulgar	bd07aefef2967f1c2895939900fd510aa976102f
1082	1	khins	xins	adj	early	1	f	vulgar	63e1c53fa35b29546aedd5ceabeb6873d761586d
1083	1	khinwe	ˈxinwe	n	cloud; mist	2	f	vulgar	04d4cf47a3f6074d61a8e4cd20ce09acd4f1cb6f
1084	1	khinweki	xiˈnweki	n	text; prose	2	f	vulgar	4ea6a6aab43d31143b2174af0b8725356843e201
1085	1	khipeg	ˈxipeg	v	moan	1	f	vulgar	2a17c2c7f95ecda6c942d2661f58187e83a96995
1086	1	khipkhe	ˈxipxe	v	eat	1	f	vulgar	af52327f2038462abc7b72b47e200779635c0d5e
1087	1	khis	xis	n	symbol; flag	2	f	vulgar	2fe744b33521caedb437a8f1093b2e5d549f8119
1088	1	khisa	ˈxisa	n	scarf	1	f	vulgar	53b4849923881a51257792164e8d2db5b926fb5e
1089	1	khisas	ˈxisas	adj	false; fake	2	f	vulgar	d59398f8579166252479bd85b971a29b046b39b3
1090	1	khisk	xisk	v	blink	1	f	vulgar	a19ec79ad3892e98c3d8c60dbaa18cc4bd4beb35
1091	1	khist	xist	v	visit	1	f	vulgar	ae16e9cd1e48bf65b55386ba75599e7457166c9c
1092	1	khistulch	ˈxistulʧ	n	visitor	1	t	vulgar	da3fcd88bd821019578b29fdb6340a17447858bb
1093	1	khiswi	ˈxiswi	n	cheek	1	f	vulgar	c7b3dc4b100438ced2932a7a2d1b596400c7420c
1094	1	khitdowch	ˈxitdowʧ	n	summary	1	f	vulgar	7dbca066261735d9f4dbe87725f7f0eebf7272a0
1095	1	khitn	xitn	v	penetrate	1	f	vulgar	c4285758b1d18ba2f1f5e01bf00189ed87e6819b
1096	1	khits	xiʦ	adv	almost	1	f	vulgar	6a5399af8755a1f4be5baa59acc3e48e84be70b1
1097	1	khitsa	ˈxiʦa	n	bedroom	1	f	vulgar	802631583f11928e7adddf8e3ea3f248880175c8
1098	1	khitutsne	xiˈtuʦne	v	devastate	1	f	vulgar	970cfebee684ce5ffc7070060d0734bb5d8014c9
1099	1	khiwch	xiwʧ	v	starve	1	f	vulgar	277772a262984d14bb2c6b59d0dfb620dbae6439
1100	1	khiws	xiws	n	proverb	1	f	vulgar	1e5fe5c261d42fb8d5d541cf551cf409c3ba7695
1101	1	kho	xo	v	be (located); stay	2	f	vulgar	56117df52ee03db374e5684d8d817d50c5095873
1102	1	khob	xob	n	flour	1	f	vulgar	45adc9914c2cadb15d723fe1085a15fb06888b06
1103	1	khobn	xobn	n	mood	1	f	vulgar	900697de3752753e31dcd39a0c768e32b6d1c3e9
1104	1	khoch	xoʧ	n	secret	1	f	vulgar	3ee75e6d56d844023083e2a4426b44229061ecc5
1105	1	khodn	xodn	n	tool; appliance; weapon; machine; fixture	5	f	vulgar	649d3cffa4c65291fb2f30584e9ef8b3e0ebbff4
1106	1	khog	xog	n	rodent	1	f	vulgar	b0495cd416a2a955327f88b939b4550fa342d0f6
1107	1	khoha	ˈxoha	n	process; procedure	2	f	vulgar	94faad0802a7ebfa21ba7f21d0343e3fbda6afb0
1108	1	khohich	ˈxohiʧ	n	business	1	f	vulgar	0475b543e8ff96645638794c5261cf800db7edd3
1109	1	khohku	ˈxohku	adj	reverse	1	f	vulgar	d49727d1418a7e82a652715e76d099ac766cf6de
1110	1	khok	xok	n	curve	1	f	vulgar	13e47a0e2a0cb85e1fd0345a0c71d3ea047c5b96
1111	1	khokhniwpuk	xoxˈniwpuk	n	nephew	1	f	vulgar	f1dd13476a653a076c288172e354c5b02149dadd
1112	1	khokhok	ˈxoxok	n	result; outcome	2	f	vulgar	4eb8e6c96cbd4051b86b6dcee3df5a446b24e95c
1113	1	khokni	ˈxokni	adj	sore	1	f	vulgar	cfc78afa014eaad34059c670b07a0c9628101295
1114	1	khokse	ˈxokse	n	cynic	1	f	vulgar	6847186d44c87eac0a34faa4b50cf77210d3baca
1115	1	khol	xol	v	can	1	f	vulgar	bd60461796e219e661fd7a38e4c553c21a6f3174
1116	1	khold	xold	v	annoy; bother; agitate; exacerbate	4	f	vulgar	698b9a37f7659ea5731596ca6567eb592f94459d
1117	1	kholl	xoll	n	rope	1	f	vulgar	f3b832488044d854d7afaefa1a313945e7d29c20
1118	1	khols	xols	n	dart	1	f	vulgar	8e18b20a6e317819cb84c880ef1b99f82ac4d4f9
1119	1	khomb	xoᵐb	v	cooperate; collaborate	2	f	vulgar	0058c9c7c67271729a052063644aeb1fa130e6c8
1120	1	khons	xons	n	conference	1	f	vulgar	43f4b4dd28cecb864918fc950c3be98932a1becf
1121	1	khonw	xonw	v	inhabit	1	f	vulgar	79ce6620ecb97eba39042ecd4012289c8ca8e153
1122	1	khonyals	ˈxonjals	n	enemy	1	f	vulgar	0834ace512362f8aa23a39c911c05010bc84ac1d
1123	1	khos	xos	n	concrete; pavement	2	f	vulgar	a5ce1e1a9af446030f788bce3af210d9202ffc71
1124	1	khosk	xosk	n	diamond	1	f	vulgar	14f446bf7481b6dd165aa8fbec7618373ca0aff3
1125	1	khost	xost	n	wound; trauma; scar	3	f	vulgar	e221d21e1fe45fcbfc60c175961db62eb4b3e0b0
1126	1	khotn	xotn	n	sea	1	f	vulgar	1de69beff9105241f950f6c7ddf4c8df87483a8a
1127	1	khots	xoʦ	adj	white; blank	2	f	vulgar	c2841e0fbb8a7b523699069127a0e949bfdf006e
1128	1	khows	xows	n	doctor	1	f	vulgar	13d5e28ed4b71b2a32026e392e97700bc9173e18
1129	1	khows tsist	xows ʦist	n	dentist	1	t	vulgar	9a729e8e9f4be2c133b37ce6202e23df9dc1c531
1130	1	khoyk	xojk	n	ear	1	f	vulgar	4ddb5dcea5d912995a58ca54480e7a429a4c3a87
1131	1	khoyl	xojl	n	province	1	f	vulgar	626b983ae10d140d4d1f70f927cc135970d9fef6
1132	1	khoyt	xojt	v	dangle	1	f	vulgar	c1b7e822d3d5954a65d8e4206305fec8e9b0cbdb
1133	1	khu	xu	adj	foreign	1	f	vulgar	a8817532177aa35dd00ac7a5d21238522e7e56e7
1134	1	khub	xub	v	estimate	1	f	vulgar	79613e0460324757120179bc64976649de8fd4fd
1135	1	khubo	ˈxubo	n	zombie	1	f	vulgar	d8af489dca15b0cc69a211778a5c3e9f887dd534
1136	1	khuch	xuʧ	n	pick	1	f	vulgar	bb8df3dc26c707e6ee8f696bfde290c396d6b47d
1137	1	khuchnu	ˈxuʧnu	n	boulder; stone; slab	3	f	vulgar	bdef8e00fbb6d10f948e72c9e3720661d4bef722
1138	1	khud	xud	interj	goodbye	1	f	vulgar	ee05c833349fdcc1cd11dd2f0652f2006df47a29
1139	1	khudn	xudn	n	deputy	1	f	vulgar	734dfa05f879eff6a8dda06cd3f17ad2420dbee9
1140	1	khug	xug	n	phone	1	f	vulgar	716fe16672fa489113b71ed3671bc8e608ca537d
1141	1	khug	xug	det	your (pl)	1	f	vulgar	928ecbefb5ecef0a216693eed96472222e0c9f39
1142	1	khugch	xugʧ	n	century	1	f	vulgar	6e92c3616571c5fb6cb266cd68e621267e32b572
1143	1	khui	ˈxui	v	segregate; discriminate	2	f	vulgar	538a158165b4493e5bcabd6b19b1fd8ce6e9eea6
1144	1	khuk	xuk	n	path; track; avenue; direction (way)	4	f	vulgar	2eb9c6bf8c022d068afaf8cc5af6ab5db792cc23
1145	1	khukh	xux	n	louse	1	f	vulgar	609be3d40d8d5784451c6d546ef9d612c52bf0e4
1146	1	khul	xul	v	drop	1	f	vulgar	fad4acf0af10da2366e6a9b387b70947112f6581
1147	1	khull	xull	n	fraud; hoax	2	f	vulgar	ad8c3e75fada9fc9a679155a820bf2cccf7d4a7b
1148	1	khuls	xuls	v	deserve	1	f	vulgar	7af81bb76aadd29f24525c79e01a5f9fb056bc8a
1149	1	khults	xulʦ	n	impulse	1	f	vulgar	4a13dd2e0968efbce89becd0d4c8c444b845bd05
1150	1	khumb	xuᵐb	adj	general; generic	2	f	vulgar	96ea4d6a39e89ace560727ad91c3d93f23bc8a00
1151	1	khund	xuⁿd	v	reflect	1	f	vulgar	d9ea3c62af6875ea791ce9edf1aa26e3c7d7e449
1152	1	khundob	ˈxuⁿdob	n	accident	1	f	vulgar	713e0ce1d649a9e44ac672abdd90464292d73c0c
1153	1	khunge	ˈxunge	n	dash	1	f	vulgar	b7cf8282183a0a4472aec20909472b924e3836d7
1154	1	khungets	ˈxuᵑgeʦ	adj	green; sick	2	f	vulgar	a84bc4427b87d473f06c153125f2e979e0c4512d
1155	1	khuns	xuns	adj	certain; sure	2	f	vulgar	6d068c87bd54d904d19ebd25801f8c60900eb1b8
1156	1	khunsisk	ˈxunsisk	adv	certainly	1	t	vulgar	ca4b62325837b56407f7551380b22e55cd4f2068
1157	1	khunya	ˈxunja	v	suppress; squash	2	f	vulgar	2ebe0798fe4c4f064601090b6fcaccbde6227b8a
1158	1	khupi	ˈxupi	adj	cool (slightly cold)	1	f	vulgar	ed2a93dea7936c761fef0e8c9506eb6a2bd19ba1
1159	1	khupto	ˈxupto	adj	opposite	1	f	vulgar	e0a9a529fbdfae8dc593a4f96b233af623999f0f
1160	1	khus	xus	conj	than	1	f	vulgar	9568740f1fb8b95937463d4b55977549a9ea40f9
1161	1	khusk	xusk	n	flavor	1	f	vulgar	fc2b82f8e8fd8dd95d171ef18c89a0e034bea5ea
1162	1	khutn	xutn	adv	tomorrow	1	f	vulgar	78aa0c7c39a015552f161496c4ad41f2d03baed0
1163	1	khuts	xuʦ	num	two	1	f	vulgar	d3d079f2b89f3d34594f388bd269f63b44ed3ff1
1164	1	khutsukh	ˈxuʦux	n	champion	1	f	vulgar	83b45305188c56d3f61396b7ac7a7b66e674f770
1165	1	khuyk	xujk	n	gap	1	f	vulgar	66700759b2d48be1b95d8fa921e7c2e76b10323f
1166	1	khuyl	xujl	v	embarrass; humiliate	2	f	vulgar	98c7280da9f6ec1c933d46fdcc6c8be13ecf2205
1167	1	ki	ki	conj	but	1	f	vulgar	aee91b62264346d5d4208316288ab134ce8a5e00
1168	1	kib	kib	conj	until	1	f	vulgar	0117babdba06a932920d309a33fe71e92d327c05
1169	1	kibn	kibn	n	manual	1	f	vulgar	04dac02925d11025b471742d37ef0c4f8b5c291a
1170	1	kich	kiʧ	n	star	1	f	vulgar	797a4aa45503740671962cbd960780ffcff8f020
1171	1	kichsi	ˈkiʧsi	v	concentrate; focus	2	f	vulgar	fae184eccc4db4fca8222bae5ffacff55fb5b895
1172	1	kichtok	ˈkiʧtok	n	chicken; fowl; poultry	3	f	vulgar	72f043f8e7be3bfe9a7622e5eb24a227c9fc6dd8
1173	1	kid	kid	n	base; ground	2	f	vulgar	32f56d8b0b3adaa608e25429bdc4bc690844d168
1174	1	kid	kid	pron	I	1	f	vulgar	fea8456e9a710faf491c07e458d325f6107a1520
1175	1	kidi	ˈkidi	v	differ	1	f	vulgar	2f968dc5e599313e5d02e7cf9526e72a486a78f0
1176	1	kidn	kidn	adj	pink	1	f	vulgar	eab812a07c1baa29408d655b5b6ace2613d0235e
1177	1	kiepyo	kiˈepjo	n	will	1	f	vulgar	0720f9eb23b4610e03f6f011d0f6aa9b586dc6d8
1178	1	kig	kig	v	generate	1	f	vulgar	9f32a94268cba79831a5331140302d2ff4f02926
1179	1	kigch	kigʧ	det	my	1	f	vulgar	e9716282f65af7ebd05da512de3587c0f07844ac
1180	1	kigdawts	ˈkigdawʦ	n	line	1	f	vulgar	dda5d18eff69a834484422002aa3b6efce19b418
1181	1	kiha	ˈkiha	n	passion	1	f	vulgar	7895797c803f481e8a59046411228430bff71ec9
1182	1	kihe	ˈkihe	n	abuse	1	f	vulgar	e80c9067ba593de1db31a07d3df2c13a16225f82
1183	1	kiheots	kiˈheoʦ	v	abuse	1	t	vulgar	4050fad7934278bf41448880f5f76ba322b65b99
1184	1	kihi	ˈkihi	v	lack	1	f	vulgar	0f7aaa0900bc00bc4c3dc6be61d99d1beb8b5f79
1185	1	kihib	ˈkihib	n	ceremony	1	f	vulgar	0c0a319e7a0f2edf9f47a2ce6264ee09a3eebfb5
1186	1	kihke	ˈkihke	v	launch; cast; embark	3	f	vulgar	78badb516ee25071a404a8fda3cbf5ab8a6e726f
1187	1	kihlu	ˈkihlu	v	dance	1	f	vulgar	eb7eb3e766bdaeb6e5b0bf2c05fb06b20661131c
1188	1	kihlulch	ˈkihlulʧ	n	dancer	1	t	vulgar	ae7b41f62e2f356487cef54f4222fa4cd90547e6
1189	1	kiho	ˈkiho	v	spank	1	f	vulgar	d36021634c1a2dbf1dad292f5f7359f47a59b997
1190	1	kihosk	ˈkihosk	v	drown; drench; saturate	3	f	vulgar	4ede40e2b0d0d469dd59e7f6401aeae9e7d7f43a
1191	1	kihwu	ˈkihwu	n	elbow	1	f	vulgar	8608150cc3004d12258b54ed111077e9135af097
1192	1	kik	kik	adj	poor; weak; sick; fragile	4	f	vulgar	be06152224fe26aabd03b450057becabef81e976
1193	1	kike	ˈkike	n	store; shop; salon; office	4	f	vulgar	ebbf0ba9520c22f6dd0d51f38e66d7b13a343fcf
1194	1	kikesk	ˈkikesk	adj	vacant	1	f	vulgar	c4368a45c005b9cf8528d3fd4086f1d877796e5a
1195	1	kikh	kix	n	bird	1	f	vulgar	9e02a2646ce6699a94922d276041d08ae2ad43f7
1196	1	kikhkahe	kixˈkahe	n	ship	1	f	vulgar	f9d3c91eb52495ce9543f9c0e645d1d4aa20fb07
1197	1	kikhki	ˈkixki	conj	when	1	f	vulgar	1b2e4f91e065afa24ab22e0aac875a5333a15023
1198	1	kikhkis	ˈkixkis	n	vulture	1	f	vulgar	09893e3f3dae5358afd6c3baf4ebc74ac88264bf
1199	1	kikhnob	ˈkixnob	n	mat; rug	2	f	vulgar	f1163273ba4522aa57fab8f36107b5295bb3cbf3
1200	1	kikniko	kikˈniko	v	admit; confess; affirm	3	f	vulgar	cef4e0ca3c5fba0587b3ba9b8fa138febb5f7a93
1201	1	kiku	ˈkiku	v	collect; congregate	2	f	vulgar	69cb703b30ebfadd8a68a42228624ae597666583
1202	1	kil	kil	n	boy	1	f	vulgar	1b3f48c56748b8178f8dd437f8f0f365167174dc
1203	1	kilch	kilʧ	interj	yes	1	f	vulgar	8cc8523e8435c8e548da23a15d43c7871bbadf4b
1204	1	kilkh	kilx	n	belly	1	f	vulgar	38f9ed9d2bb12e978c4310ea418567f38f84d190
1205	1	kilkohku	kilˈkohku	n	paragraph	1	f	vulgar	a36b87525e720a952917b28c0204a3aebec14d80
1206	1	killi	ˈkilli	pron	someone; somebody	2	f	vulgar	f14c0f95b8dbf54164c4de9e7b0bfc67294beebf
1207	1	kilp	kilp	adj	same	1	f	vulgar	4512e2fb11dddae24223ef6fe766d8957018fc90
1208	1	kils	kils	v	masturbate	1	f	vulgar	369e06bb532563a9bff75dca435ac7e93974557a
1209	1	kilt	kilt	v	study; examine	2	f	vulgar	f7fbb129152b82ad7a0eb3b96f9e8f2e2f57c539
1210	1	kiltsil	ˈkilʦil	n	toast	1	f	vulgar	e8cf5f8d027b8ad034ef542d21ad499541a70f5d
1211	1	kimb	kiᵐb	v	know (a fact); know (be acquainted with)	2	f	vulgar	752a5f1bb3241487f9fa90eb3e7ec8db54f9d841
1212	1	kimbik	ˈkiᵐbik	n	knowledge	1	t	vulgar	04fc65fed66b8996473c579cc75ef7a427538e8c
1213	1	kinbul	ˈkinbul	v	trade	1	f	vulgar	aa8bb08d305b8a5cd3382f2eef74f763e9df2159
1214	1	kinbululch	kinˈbululʧ	n	trader	1	t	vulgar	f82ac29e029e23b7343e81bfb30d70625f7367bb
1215	1	kinchag	ˈkinʧag	adj	sudden; abrupt	2	f	vulgar	31c0041cf914a3ab234a427dcb554ca63d64a9a7
1216	1	kinchagisk	kinˈʧagisk	adv	suddenly	1	t	vulgar	547cfeb2a69ccbb356d4d76a28c64331f4328cde
1217	1	kinchak	ˈkinʧak	v	cost	1	f	vulgar	e5e35f40c3025b93bc53901e33bd1b2e27013142
1218	1	kinchu	ˈkinʧu	n	ramp	1	f	vulgar	65de30fe587b6ba274d1ef1ddb973dfe9b70fe87
1219	1	kind	kiⁿd	num	million	1	f	vulgar	8ee88ac64c392c5abed609580fe806702c63e048
1220	1	kindu	ˈkindu	n	oasis	1	f	vulgar	3328dbaf5a8245aecc73e9a37587f0909c2249ed
1221	1	kine	ˈkine	n	receipt	1	f	vulgar	d258dd3ea6fb85a5408ce1b1d60469634c3db6a5
1222	1	king	kiᵑg	v	betray	1	f	vulgar	d869dda6982deb65b9bd4b107af1d9a3c385ebb7
1223	1	kingug	ˈkingug	n	spouse	1	f	vulgar	cd4588977617b3da416059bba45035a3150815db
1224	1	kinhe	ˈkinhe	adv	nevertheless; regardless; even though	3	f	vulgar	dc8ae7c4cfcbf884cb584b4fbaaebd6bdcd2c230
1225	1	kinkh	kinx	prep	with (accompanied by)	1	f	vulgar	637431ffb5bfb3926efecd942e14927df839c4bd
1226	1	kinna	ˈkinna	n	stew	1	f	vulgar	6bae246d32bbab459a9ff171bf1e04a7c482a62d
1227	1	kinoba	kiˈnoba	v	charm	1	f	vulgar	52867a3c40eaea7c7183b53b85a0839cc6059621
1228	1	kinpi	ˈkinpi	n	destiny; fate	2	f	vulgar	b7aa416907b427c7019ac363df9d2d954b24bf8f
1229	1	kins	kins	adj	relevant	1	f	vulgar	553099d806f13268807a6c0373641f7aee7d6ecf
1230	1	kipkhe	ˈkipxe	adj	cool (fashionable)	1	f	vulgar	e7f3777ea670c8a023f7be3ba52a6e1b7b62bd89
1231	1	kipkhek	ˈkipxek	n	cloth; fabric; textile; rag; napkin	5	f	vulgar	6d7df054da391ade5c7667857668e57e42c59c2d
1232	1	kipte	ˈkipte	v	respond; answer; reply	3	f	vulgar	bc77490ed63a5907566206979283b0555765c672
1233	1	kipte	ˈkipte	n	answer	1	t	vulgar	cbc874fc8333ed4c853cd0b5913a41ab6fedce43
1234	1	kipwich	ˈkipwiʧ	adj	previous	1	f	vulgar	9d0cf4db80dd6803d8fc79e17d2f8cb4b5f59d9d
1235	1	kipwichisk	kiˈpwiʧisk	adv	previously	1	t	vulgar	0340be26775f771e91d9ab124e862c81e951f857
1236	1	kipyol	ˈkipjol	v	bid	1	f	vulgar	527f59473f1ae8408e8fd116c4289df0500ac340
1237	1	kis	kis	prep	from	1	f	vulgar	f1f137f6d7c0f96260ac530ec28dc5504aa837fb
1238	1	kisk	kisk	v	settle	1	f	vulgar	b7698057732a50b659ac34b46e3c1e038e1d50b0
1239	1	kiso	ˈkiso	v	teach; instruct; educate; coach; explain; train	6	f	vulgar	b8816dc3a87b99f3a57619fecc432c12ddb425c0
1240	1	kist	kist	n	witch	1	f	vulgar	2fc89898ca6a78bcd2103e94ed49b372099d16c9
1241	1	kiswo	ˈkiswo	n	premise; thesis	2	f	vulgar	a7e1353eafc95a26cec9058920a2c09234a5ad2b
1242	1	kitbilkh	ˈkitbilx	n	soldier; veteran	2	f	vulgar	96d332c7ee3c8c099a6e1ceb6ab973c32ed5d640
1243	1	kitchis	ˈkitʧis	n	mind	1	f	vulgar	37be0271b02880f7a85a71794057297688c5a9be
1244	1	kitcho	ˈkitʧo	adj	crazy; insane	2	f	vulgar	d66ce1c3c9cb85c573977a800c9f08577bf5a851
1245	1	kitdach	ˈkitdaʧ	n	demise	1	f	vulgar	bd188bfc0340fe0a1bcf8dc8965ee346ed1d2716
1246	1	kitn	kitn	v	squeeze; clutch	2	f	vulgar	954d215755628dffe4317b3a9f8a66ab335f97e0
1247	1	kitna	ˈkitna	n	twilight	1	f	vulgar	6ab7d91c9c2f448f230314c24a8ee9268f6fafe0
1248	1	kitnas	ˈkitnas	n	biology	1	f	vulgar	6cb4674a4021ae41b40d8f25170ff275ebf47d21
1249	1	kitnuk	ˈkitnuk	v	sentence; punish	2	f	vulgar	7270993d78ae07edac88501603f88e6661c4ff1f
1250	1	kits	kiʦ	dem	this	1	f	vulgar	3e50241c9165eb020e0363085599fbacdf465486
1251	1	kits	kiʦ	pron	this	1	t	vulgar	58c28018665f108e293acec4228ce2ca00cbe940
1252	1	kittas	ˈkittas	n	bastard	1	f	vulgar	d86b66c354503cc9092d06ed3ebb21d86024a428
1253	1	kiwch	kiwʧ	n	architecture	1	f	vulgar	f1f7025fd75f17b24f74641c408bd4ac588173b8
1254	1	kiwka	ˈkiwka	n	pyramid	1	f	vulgar	92f3e84a1e443235545c8ac52f84514b617071d0
1255	1	kiwki	ˈkiwki	prep	versus	1	f	vulgar	b2fd445c0bcca5ef20195419f43521c81deb53bc
1256	1	kiws	kiws	n	diameter	1	f	vulgar	8d53aab06125772593a12f8c4a096abc12b8599e
1257	1	ko	ko	prep	in; within; into	3	f	vulgar	48e49c8ece9ecc7f6de2a88bd6790167a49d72a9
1258	1	kob	kob	n	committee; tribunal	2	f	vulgar	f629e34015eea8036f3dda238470b2ea0ba30f16
1259	1	kobilch	ˈkobilʧ	v	contribute	1	f	vulgar	44170aa7e19f3028e8aa8aacd50c913405f55f9a
1260	1	koblel	ˈkoblel	v	muffle	1	f	vulgar	1983b6cfcabc606393fb9b81f425b25a7c758d3b
1261	1	kobn	kobn	n	piece; member; item; segment	4	f	vulgar	8e5b6aff124af022ade79bcbdc2fada9a49457b3
1262	1	kobn tsed	kobn ʦed	n	citizen	1	t	vulgar	62e5289d21e78975282479407b728506305a1d24
1263	1	kobo	ˈkobo	n	scar	1	f	vulgar	9d0d235fa400548ec4ccf2a6c81f1a7f1d1e1a64
1264	1	kobso	ˈkobso	v	earn	1	f	vulgar	705f93fa45ef69b1d3b59b1753e8617d44613e67
1265	1	koch	koʧ	v	stroke	1	f	vulgar	e5f671d083baf0099fbf07a3dbe2602155fe119a
1266	1	kochtihi	koʧˈtihi	adj	loud; noisy	2	f	vulgar	3951b9fe35f2573fb73ba133aae828ac947a399f
1267	1	koda	ˈkoda	v	murmur; hum	2	f	vulgar	3b0df6e55727a3d55a5c86c751fc56c6ce9d5bbd
1268	1	kodyu	ˈkodju	n	forest; jungle	2	f	vulgar	eefa318dec579e167de95a05a6f0b3ce70f5adb4
1269	1	kog	kog	v	tell; speak; state; declare; mention	5	f	vulgar	250fadb71e54a2f100217834755694c17d8d2f05
1270	1	kogch	kogʧ	n	volcano	1	f	vulgar	6592959ece0411c94116ca28a87c2dc7878fe9ce
1271	1	koghi	ˈkoghi	n	novice; rookie	2	f	vulgar	7598767595f564380d0a692f9a0c0bfdc2fc8554
1272	1	kogyos	ˈkogjos	n	lamb; victim	2	f	vulgar	01d6c1b5b6abb22b9d5ef9061986aee4f1f249b1
1273	1	kohayk	ˈkohajk	n	citadel	1	f	vulgar	c54854efcc84da6aaa8cc2163aff02e6e8e1cfc4
1274	1	kohe	ˈkohe	n	magnet	1	f	vulgar	3ec6e5ccfb9945c213a4cd361be205cc8b510052
1275	1	kohist	ˈkohist	n	craft	1	f	vulgar	e9e3ec92fb12bfdbb319e1dd3331e5c68e1508be
1276	1	kohkik	ˈkohkik	v	hike	1	f	vulgar	84a2c9191b76d60b5daf380337a719c71259a98a
1277	1	kohu	ˈkohu	v	negotiate	1	f	vulgar	3d23aa85569c001c13b1d7f2035490bf60d91e02
1278	1	kohwi	ˈkohwi	n	cliff	1	f	vulgar	f078f87c82a3c8c3d698f85218f2c214094060a1
1279	1	kok	kok	n	figure	1	f	vulgar	55b18b0eca6cdea963cd900c835a9f9831649b6c
1280	1	kokh	kox	adv	that	1	f	vulgar	a782e0d84a62d2ccffe18893331720959466e553
1281	1	kokheg	ˈkoxeg	v	erode	1	f	vulgar	72911a387969d201913e322df0aa758b4737d029
1282	1	kokhgel	ˈkoxgel	adj	best	1	f	vulgar	3b8094be213b409c993f0bc691408732b7fb5b28
1283	1	kokhi	ˈkoxi	n	hair (of body); fur	2	f	vulgar	cfbbeaf7457ffe5d46aa08c3d9ea56b3299112a8
1284	1	kokhsob	ˈkoxsob	n	canopy	1	f	vulgar	085ce96a5dbe218d6bba4ed6f69dd057d8d635a2
1285	1	koktsu	ˈkokʦu	n	hammer	1	f	vulgar	aa5ad007508b6512b38523999a9005e829701472
1286	1	kol	kol	v	understand; realize	2	f	vulgar	6a99e32702589178219dcd451680e385ec0dc345
1287	1	kolb	kolb	n	galaxy	1	f	vulgar	2fa68111be41a26ef7dc046ff85117264fba09c7
1288	1	kolbald	ˈkolbald	n	sympathy; empathy	2	f	vulgar	4384b9d0268e2c79139923ec293ff6a3b58b0246
1289	1	kolch	kolʧ	n	needle	1	f	vulgar	23235568211c721d88641c467e67578b36652f0f
1290	1	kold	kold	n	garment	1	f	vulgar	2390d27294166af9bb9514b192ad3dde83353e09
1291	1	kolhi	ˈkolhi	n	temperature	1	f	vulgar	75b1828093df3e654bc0db4ff2f1cd62c726ae84
1292	1	kolkh	kolx	v	clarify	1	f	vulgar	c8d4df87d8f58d85a226401f498a7f1743cc99d8
1293	1	koll	koll	adj	free	1	f	vulgar	442e828cca1b5a30521db81d2f1ebf0f60768fb3
1294	1	kols	kols	n	back (of body); back (reverse side)	2	f	vulgar	843cfb2018e9002f193640a65ff752daba67b247
1295	1	kolts	kolʦ	n	memoir	1	f	vulgar	08d0140bd8f42350eee50f570be41c253b906264
1296	1	koltsodn	ˈkolʦodn	n	sentence	1	f	vulgar	8f2b5149ad4401ae4cd971bd5c797f033ebd8a12
1297	1	komb	koᵐb	n	moment	1	f	vulgar	b1427e5da8ef1f8e1611a054b90dd19093cdf9b9
1298	1	kombuch	ˈkoᵐbuʧ	n	orchard; plantation	2	f	vulgar	48cf8b62ad2b7d04fb510f58884fc7e5031ff2a6
1299	1	koncha	ˈkonʧa	n	compliment	1	f	vulgar	52039932573404aa424b3ec43ad2342e6f28a3cc
1300	1	kond	koⁿd	num	four	1	f	vulgar	34ae2d0f8847d8ec4a26e6658bc18017e30b6d27
1301	1	kondo	ˈkondo	v	swirl	1	f	vulgar	e02bb56dc66d034623fe5e1684f022be2e41ce08
1302	1	kondo	ˈkoⁿdo	v	ignore; neglect; overlook	3	f	vulgar	9f737953d3bba98a6f5f868f7e3f559ab33493fe
1303	1	kondots	ˈkoⁿdoʦ	n	double	1	f	vulgar	d7f68188fd08bd77c297955cf98a23d99147647e
1304	1	konkh	konx	n	rose	1	f	vulgar	509e59ec27f7f2caa3dc23423a1a01a98e5cd8b3
1305	1	konnu	ˈkonnu	n	apparatus	1	f	vulgar	6a1aad51290a57b61afa58c646427f2416cf5732
1306	1	kons	kons	n	acronym	1	f	vulgar	c911be2f518462cf1e6919b5969b0a226e7a5417
1307	1	konw	konw	n	luck	1	f	vulgar	f7cd14161680ed40e768fe3e7b2a5285733f47b7
1308	1	konwusk	ˈkonwusk	n	cheese	1	f	vulgar	f4cb25ba6dcdd78ebf86ed9254fdf687bcfd5155
1309	1	koptemb	ˈkopteᵐb	v	convict	1	f	vulgar	34043784e38bd2620b08d337b78dba4ba8bbcd6d
1310	1	kos	kos	det	such	1	f	vulgar	aa2f9baeee5cca990e461652f35d4facb1967283
1311	1	kosi	ˈkosi	adv	only; merely; hardly	3	f	vulgar	5401675b415fd1c5c861301b8c24cf6b9195b1cc
1312	1	kosso	ˈkosso	n	chime	1	f	vulgar	c432f1ef9a9ba557a5660c7dfc80d9c5d270cd55
1313	1	kost	kost	det	more	1	f	vulgar	ce54cc88d28b2fbf8a799271d93b557ec34601c6
1314	1	kotchusk	ˈkotʧusk	n	stock	1	f	vulgar	7aa704c042eac2ae7c7484ac5990006e4f84bbac
1315	1	kotkha	ˈkotxa	v	matter	1	f	vulgar	4946494a122ab19cb5201b6ce014f842b2930df5
1316	1	kotn	kotn	v	peel	1	f	vulgar	e3cb6502731047e10c322a0685d165d6c266dc09
1317	1	kots	koʦ	v	gain; earn	2	f	vulgar	b2427596d36088187280d98d2f4213eb735d7e3b
1318	1	kotsi	ˈkoʦi	v	vomit	1	f	vulgar	8c98a5f4fdf71e2c8d34d0aa6e442ad793d5d89d
1319	1	kotsnutseyt	koʦˈnuʦejt	v	attend; date; go out; show up	4	f	vulgar	9cd470bfccd4fafa3acf2a27a398bd8d22d53bc3
1320	1	kotta	ˈkotta	v	care	1	f	vulgar	4d4f45ef623deafff343caa587420f3463e8e791
1321	1	kotta	ˈkotta	n	care	1	t	vulgar	89d558e1752cb791e2b2cbf4fb36ba5f392fb730
1322	1	kottai	kotˈtai	adj	careful	1	t	vulgar	b60192fb81585a880c1c8ae4cb2b9f6695ddf5d6
1323	1	kou	ˈkou	n	bear	1	f	vulgar	bd9bb785a55d5216bf71babb2ba9f17169a15350
1324	1	kowch	kowʧ	n	tribute	1	f	vulgar	d7829abb9846acae1a8b99f880d392405c212799
1325	1	kowidn	ˈkowidn	v	sustain; survive	2	f	vulgar	459e51e345f8b5956d36ab2d6247159cc699f394
1326	1	kowpe	ˈkowpe	n	lava	1	f	vulgar	2531a4be9cde85b83100d36ac5ce5f7886403e70
1327	1	koyk	kojk	n	woman; wife; mother	3	f	vulgar	da92b93d61f7a26c1864ec5dec9e5d0ad9835b8c
1328	1	koyti	ˈkojti	adj	fragile	1	f	vulgar	72683fd42960b8385d1c0410efe605225fc6b80c
1329	1	koyto	ˈkojto	adj	skilled	1	f	vulgar	9e222e5572c2059753d6d43dec2828f69603bbf9
1330	1	ku	ku	prep	about; concerning; regarding	3	f	vulgar	98160602ec3dfe7d9ba59a2cfa2fbf5cb098799e
1331	1	kub	kub	n	flag	1	f	vulgar	b6182e267a8f944e28a2c4d95174a7eff43aaa30
1332	1	kubn	kubn	v	appeal	1	f	vulgar	b30f8745c58c89be14388a99bb398d9be83efcef
1333	1	kuchnilp	ˈkuʧnilp	n	hay	1	f	vulgar	d52637fb7fdf7463439362d887c6c10d5d8d42bf
1334	1	kuchu	ˈkuʧu	adj	bad; evil	2	f	vulgar	7c3fbaf8abffa12617267b128a13860742e528b7
1335	1	kud	kud	prep	for (in favor of)	1	f	vulgar	31746571c8a6c67f52fd9c45f28e3c73436a752d
1336	1	kudyi	ˈkudji	n	danger; risk; threat	3	f	vulgar	d4a857fe02fff87c61a3fca3f33a5bbec46d8db9
1337	1	kudyitno	kuˈdjitno	n	population	1	f	vulgar	7bb1075e4e03d4faff569c3747cbca4f8e0712c8
1338	1	kudyitnoots	ˌkudjitˈnooʦ	v	populate	1	t	vulgar	9478798997a768d5df49b381e2d5745c99e61c88
1339	1	kuehkits	kuˈehkiʦ	v	start; begin	2	f	vulgar	9958fabd3bf23820a6d124ba0c67f7398591cfdd
1340	1	kuenw	ˈkuenw	n	niece	1	f	vulgar	eb713774911a83e6d39aa19f6765395366bc3ef5
1341	1	kug	kug	n	hour	1	f	vulgar	3a8e065e2dc276f89e6be0f1d4be3fb9056e99ab
1342	1	kugch	kugʧ	n	heat	1	f	vulgar	c12075c8c9ba1c6249cf61e790acf56be918cc7e
1343	1	kuhloch	ˈkuhloʧ	v	win	1	f	vulgar	baddcbb74a5cb1f85576e28a54ac3845ee77407e
1344	1	kuhwus	ˈkuhwus	v	splash	1	f	vulgar	bf6a6de583cfaa83b0154118c7e657cff2c4aa53
1345	1	kuk	kuk	adj	thin (slender); slim	2	f	vulgar	be211953d3cb6cb39ba3e5d6d6c22d4548d626e1
1346	1	kukha	ˈkukha	n	string	1	f	vulgar	33a8295b4a53dd6c3d93ba968fbe7ca9690b5cbd
1347	1	kukhke	ˈkuxke	adj	hollow	1	f	vulgar	42e786fea11b6458a35b161caf139b39c15b1efd
1348	1	kukhsi	ˈkuxsi	n	fog	1	f	vulgar	b549d70ed073661164b78a8e5b334c5f25c81b28
1349	1	kuku	ˈkuku	v	abolish	1	f	vulgar	2fba8c9ec6805131359cc8eb20fd5e55d89272a5
1350	1	kukulp	ˈkukulp	adj	alone	1	f	vulgar	2f51218fe6f742086fec61bd6d163ea70281c1b5
1351	1	kul	kul	v	need (require); need (lack)	2	f	vulgar	05079b037ec05ce12601d131ec59dfbfde7a9171
1352	1	kul	kul	n	need	1	t	vulgar	7a6895df46c618108b7b7a65dff31e0929084e6a
1353	1	kulbokhki	kulˈboxki	n	bone	1	f	vulgar	34e969daf4caecad9460cd0e33c282881145785e
1354	1	kuld	kuld	n	apology	1	f	vulgar	3d4c6516abe012328e01b54abc3394ef9573bb77
1355	1	kulka	ˈkulka	n	father	1	f	vulgar	cc1ddf63a2f641aa98a13d5311aeaf6cff13ec03
1356	1	kulkh	kulx	n	vehicle	1	f	vulgar	fe46d179c9470fca40aa9ffef8831245b36e3124
1357	1	kull	kull	n	comment	1	f	vulgar	08a510db3bfa48c5ab44e242649d0f8a0dbfd954
1358	1	kullo	ˈkullo	n	vision	1	f	vulgar	0a3cc21b68b74f63b43123a5d3983a3d674d9513
1359	1	kulp	kulp	prep	without	1	f	vulgar	344178325d78c75310c371ff6ad2bbcaf784cab2
1360	1	kuls	kuls	adj	quiet; calm; patient; shy; reluctant	5	f	vulgar	564fb5b9184a9d7eab97c8f5ad3108f1f36df2a1
1361	1	kult	kult	v	have; take; receive; capture; collect; carry; seize; understand; eat; remove; take out; deprive; take away; must; have to; possess; comprehend; fathom; grasp; include; gather; clutch; grip; deposit; expel; evacuate; accumulate; compile; huddle	29	f	vulgar	934b5fd1429beb890b108a559c0ba9144aed5df8
1362	1	kults	kulʦ	adj	basic	1	f	vulgar	cd973c50e145b242be85ac57b4f48032aa53cb43
1363	1	kumb	kuᵐb	v	smell (sense with nose)	1	f	vulgar	50f4ea9e038d4a3a266c9ef3a50acbd6ce406db3
1364	1	kunas	ˈkunas	n	group; crowd; party	3	f	vulgar	f7ad260f1dbeac479332e9913fd368076c5997ef
1365	1	kund	kuⁿd	v	invent	1	f	vulgar	f5099bf6f4534598a61bd2a7165e13bb0965c120
1366	1	kundikhek	kunˈdixek	v	interfere	1	f	vulgar	53f2ad0a499e0ee1ebd2d9aba056e9539daa57a7
1367	1	kung	kuᵑg	n	peasant	1	f	vulgar	b885af450806b4d29b0699a2cbd7b6c4c487e5c2
1368	1	kunga	ˈkuᵑga	n	bat (winged mammal)	1	f	vulgar	fe0442e694be3d303ab643dee3b419894d073043
1369	1	kungi	ˈkuᵑgi	v	state; declare; say	3	f	vulgar	7e486c59a89146746d1ae1f91742886fcf4e3631
1370	1	kunnokh	ˈkunnox	n	corpse; carcass	2	f	vulgar	9637f4228204f09e17370426cd2fdfab90a3d06b
1371	1	kuno	ˈkuno	v	shoot; fire (detonate weapon); hurl	3	f	vulgar	65b777185841c5886df518e1ae7300a4b0384d97
1372	1	kunw	kunw	v	hurt; injure	2	f	vulgar	b9303c5f59ccda15182081edcf26c1b9aa9e4055
1373	1	kunya	ˈkunja	v	wreck; ruin; spoil	3	f	vulgar	82d231f961ab0a6a347bfafd700b90569470cf99
1374	1	kupta	ˈkupta	v	duck	1	f	vulgar	f2b2f1e4514542e7c081400266b1280a3fdf08aa
1375	1	kupti	ˈkupti	v	pollute; infect; contaminate	3	f	vulgar	872c1b28910818f34ea7a0c6b403cafb208bd7d0
1376	1	kuptik	ˈkuptik	n	infection	1	t	vulgar	619679ce608238e8839d31867503b4ea3ad6435a
1377	1	kus	kus	n	diet	1	f	vulgar	3071f17eec4537737fafdc672709b9bfd24c8663
1378	1	kusk	kusk	v	add; inject; implant; embed	4	f	vulgar	4f1737c99f5ae68534e074c8c5ccc52066f1eb0d
1379	1	kuswi	ˈkuswi	v	claim; allege	2	f	vulgar	0f750b466e71146e4a6bdd693377a614f3169b05
1380	1	kuta	ˈkuta	n	mule	1	f	vulgar	ec2cc4755160d9def75f52d533aeb9f2dd431e25
1381	1	kutchu	ˈkutʧu	n	granite	1	f	vulgar	4be708f3c909dcd5eaadd5cde3f319db036f29fe
1382	1	kutkhu	ˈkutxu	n	chord	1	f	vulgar	37a9f08f87af4824e9186180ee25921d3b1e6db2
1383	1	kutn	kutn	n	expression (facial)	1	f	vulgar	1ad5da8e58c9984235fd691957b367fa785a3e6e
1384	1	kuts	kuʦ	adj	possible; plausible	2	f	vulgar	c9f3e4670b4b7058758d5dfb7de8936de7d04a9d
1385	1	kutsa	ˈkuʦa	n	armor	1	f	vulgar	e04e30c162c503338c5ae61ffdc9b738a7831dd2
1386	1	kutya	ˈkutja	n	fan	1	f	vulgar	54c6734cd431e0c93b7b554d74b637bb7a63327d
1387	1	kuyk	kujk	v	ride	1	f	vulgar	e121ad6cf683b10e33cecef80a89128566a2d560
1388	1	kuyt	kujt	n	harvest	1	f	vulgar	ac2c9b9d0fdf682cd5430ff2362c80b1139e47b9
1389	1	kuyted	ˈkujted	n	benefit; profit	2	f	vulgar	802150e11e04e28a8192351a866a212d26223266
1390	1	kuyti	ˈkujti	adj	fast; smart; intelligent; quick	4	f	vulgar	f64c14b1ae2d8bafe836f8d0adb9312a53f18aff
1391	1	kuytisk	ˈkujtisk	adv	quickly	1	t	vulgar	30fee494652fa78da0fe8f0d2f8ba3f22c9f3371
1392	1	la	la	adj	next	1	f	vulgar	1d59bffa6e4c870457706b28649c32e19fe3c980
1393	1	labn	labn	v	certify	1	f	vulgar	a5dab86a92ba99d44cc674023030eb13c5518cc7
1394	1	labnik	ˈlabnik	n	certificate	1	t	vulgar	513811eb74c7dfe9d654bf8fc60618de543e2f64
1395	1	lach	laʧ	n	planet	1	f	vulgar	652b0a3a76f26333e99919d0127b01b791ca490f
1396	1	lad	lad	n	ledge	1	f	vulgar	dfb9a9fde507d9d9840e84333b96fb8b652f1ee2
1397	1	ladye	ˈladje	n	riot	1	f	vulgar	f526a5b1dc08da3e2eeea5cc6b373036ba796ab5
1398	1	ladyo	ˈladjo	n	wage; salary	2	f	vulgar	898fb15c15dbc5b125776ab8d3b88a3396b86811
1399	1	lag	lag	n	sheep	1	f	vulgar	8f7f930b27d16defd4dad14fe64f71841fee0c8a
1400	1	lagdiku	lagˈdiku	v	grab; clutch; grasp	3	f	vulgar	753209274053b7f20f7ec6f0aaf33d38e7efd39f
1401	1	lahumb	ˈlahuᵐb	adj	abundant; lush	2	f	vulgar	278334f340c9c540614b0c047d52a5e2b5d35678
1402	1	lakh	lax	n	bracket	1	f	vulgar	33fddb803ec710e2824bcb12014fb80e4edb5f7d
1403	1	lako	ˈlako	v	argue; testify	2	f	vulgar	a01db1fb5017925475f806f15fbd48421cface6f
1404	1	lal	lal	n	part; portion	2	f	vulgar	a02c91fcf1c8f3db65734327699bff2f70f713b6
1405	1	lalhogayt	lalˈhogajt	n	past	1	f	vulgar	b8b37cca436a08c8681c3835a33d971fd7b117f7
1406	1	lallol	ˈlallol	n	circus	1	f	vulgar	cc2eaa184d2897296969e072c9cce0af2deff4e0
1407	1	lalp	lalp	n	show (performance); play (stage play)	2	f	vulgar	3f4379762bd578de8eadfed84aaf8bfa345b9416
1408	1	lals	lals	n	ceiling	1	f	vulgar	68eb5a4a72ba9800d6035228788563e3875c1dc1
1409	1	lalts	lalʦ	adj	extreme; intense; severe	3	f	vulgar	a1a54c6e3ad193e1c6d55e51c19f8b849ae92b24
1410	1	laltseb	ˈlalʦeb	n	comfort	1	f	vulgar	8ef04e61d63d0dfe08bd79dcd22ea4fa1494825b
1411	1	lana	ˈlana	n	media	1	f	vulgar	24a9365f6d03d39d45f6811585ee97590877821d
1412	1	land	laⁿd	v	direct; conduct	2	f	vulgar	6e1bffabc348934832e8dcc9bac7f2ed311d0cf2
1413	1	lange	ˈlange	adj	weird; strange; bizarre; peculiar	4	f	vulgar	550669cc984d441d1caa84a385bfc0f73300563f
1414	1	lanpidi	lanˈpidi	n	metal	1	f	vulgar	8966db0673581ead9805512bc9f531bfcd9ae86d
1415	1	lans	lans	n	clay	1	f	vulgar	2eec2123b9fef7059fc598917b5ef5bfad2cf039
1416	1	lapto	ˈlapto	v	plant; bury; embed	3	f	vulgar	43241f46f1556144fbdbe5987aedd864964f8a29
1417	1	laso	ˈlaso	n	brush; brush (for hair)	2	f	vulgar	bec56f72e0b952973c2ed5717501b5bbdb337649
1418	1	last	last	n	memento	1	f	vulgar	1cb3b1f05e02cc657f2e10faf0f9ab220ed60db1
1419	1	latn	latn	n	language	1	f	vulgar	7ee6e90e2a258e61046065596bf561dfa684111e
1420	1	latslikh	ˈlaʦlix	v	promote	1	f	vulgar	6816ca99fe05839b0decf86cdc92e147e3c949a7
1421	1	laws	laws	v	sit; sit down	2	f	vulgar	e07b8aa62e5e1d94ce003c6c7308cc416e3dc58c
1422	1	lawsi	ˈlawsi	n	surf	1	f	vulgar	50c5b81a6a25eb436def7dde912972450b6ac94e
1423	1	layl	lajl	n	mall	1	f	vulgar	666efdc23f3ac8691738260e9c9142bb3069e671
1424	1	laylukhelt	laˈjlukhelt	v	exclaim; proclaim	2	f	vulgar	7d6c718af596edcdc30ede8866b521b84f2a56f9
1425	1	le	le	conj	and	1	f	vulgar	4c358038584d780badcde632a66a9d9555609bbd
1426	1	led	led	v	die	1	f	vulgar	40a83471ba71e15079e21b47b915d00e08104152
1427	1	ledilp	ˈledilp	adj	dead	1	t	vulgar	9beaf76874412d914e585dbbd378471e4f79d2c6
1428	1	ledn	ledn	v	sniff; smell (sense with nose)	2	f	vulgar	e7a531f65848a1fbe70ab52d5ae0af10e23ae092
1429	1	legi	ˈlegi	v	adapt	1	f	vulgar	e0282ee6a27ddc1b9efdf69ef08047a2a8aa12b3
1430	1	legolp	ˈlegolp	det	any	1	f	vulgar	fe961822fa0ba498413540913de1cf1b31310b2f
1431	1	lehi	ˈlehi	n	meadow; prairie	2	f	vulgar	2a071de36754238e5db3c7316144e18f9bb723ee
1432	1	lel	lel	adv	too; so	2	f	vulgar	e1ffce203981a72e27fab36f639b03c7f828b364
1433	1	leld	leld	adj	round	1	f	vulgar	5df15a72284ba1adb6ce3206c01c736d3406b399
1434	1	lels	lels	v	wait; expect; pause; predict; anticipate; assume; presume	7	f	vulgar	7a57320d008c689add2031248ec8cd5c579bee74
1435	1	lemb	leᵐb	n	limit; border; boundary; perimeter	4	f	vulgar	ebe7d29b981f72d84d49642ab8f3792b70731b16
1436	1	lendu	ˈlendu	n	bureaucrat	1	f	vulgar	cb531d3a3f3c0eec07e0daea7a3b0838743fd446
1437	1	leng	leᵑg	v	notice; recognize	2	f	vulgar	9a3f7fbe10dd64b2c0a9dcff6b1c37e2a1452147
1438	1	lenne	ˈlenne	v	strive	1	f	vulgar	8918def54fee200f5ad5d54bcf832d22185c5349
1439	1	lens	lens	n	band (musical group)	1	f	vulgar	6cfeb4567f0f170b195d124fcae329fa095f1143
1440	1	lest	lest	v	could	1	f	vulgar	a166898a5047f613643eaf7d91412968d2c91ef2
1441	1	leta	ˈleta	v	vote	1	f	vulgar	ba25c60182411b39846ead04f7ecf5e1b3b919d2
1442	1	lewch	lewʧ	v	stab; pierce; prick	3	f	vulgar	90bc06465b270fae51f3f835711a61a1c1041ecd
1443	1	li	li	prep	for (the purpose of)	1	f	vulgar	7e82e36862033adb9176bab14fa0f92b39e4dee7
1444	1	lib	lib	adv	once	1	f	vulgar	182736a7efb0a6a65b08631893c6ee6c0f84fa3e
1445	1	libsa	ˈlibsa	v	feed	1	f	vulgar	b3a46bc51997d3e72c0f0b928ab01fdb0cebf43c
1446	1	lid	lid	adj	sour; bitter	2	f	vulgar	cff60e1af68f45e5d66b8e381566b2bbaf41b5e5
1447	1	lihel	ˈlihel	adj	solid; sturdy; compact	3	f	vulgar	76a880ac2615efa68ab7766157faa2a0da1347c7
1448	1	lihi	ˈlihi	n	icon	1	f	vulgar	d5e4085e125012f4d1359bcfcfe4be3c6d0a67f6
1449	1	lik	lik	n	law	1	f	vulgar	2bd1c31f97f8caa3b071f4e86792fcfdd316e818
1450	1	likha	ˈlixa	v	twist; wiggle	2	f	vulgar	d4f84c1d2c250cd3845485eaad1b3fa7ab4ce1a4
1451	1	likhi	ˈlikhi	n	fuse	1	f	vulgar	c8952ce48bd8cab4ce4ed8eef2fbd6800a29306d
1452	1	likhneblo	lixˈneblo	adj	probable	1	f	vulgar	82947aa4391f7fb25255131ec34e439bef35b64e
1453	1	likhneblosk	lixˈneblosk	adv	probably	1	t	vulgar	aaced02cb3c423bd626bffe3d02b729f0a29ac8a
1454	1	likna	ˈlikna	n	hole; ditch; gap; crater; cavity; armpit	6	f	vulgar	57560d3f53a60f111718baf75413aee019f5d3da
1455	1	likulch	ˈlikulʧ	n	lawyer	1	t	vulgar	dd24fb125259605c8775277f6e5a3da8549e610c
1456	1	likuyt	ˈlikujt	adj	legal	1	t	vulgar	b5989f55e2f30282e3c1b12d7f679539ddc897f1
1457	1	lil	lil	n	drum	1	f	vulgar	e27e3d66b317507a8e834bfa2b2d9fc264142129
1458	1	lilb	lilb	v	fill	1	f	vulgar	72ca2ead84987efb8d3083974109545dc9d2883c
1459	1	lild	lild	v	hear	1	f	vulgar	d893b97093dd2bbca58352e4f3733d92e2552675
1460	1	lilkh	lilx	n	thorn	1	f	vulgar	22de007c8170c25ec97029dc4a22523e8329db90
1461	1	lilli	ˈlilli	adj	wild	1	f	vulgar	275e7774afe0ce73b0d1946a1daf55ead7a60269
1462	1	lillo	ˈlillo	v	avoid; escape	2	f	vulgar	df024a00bea42bc2992c279c1547049903f78050
1463	1	lilp	lilp	prep	along	1	f	vulgar	b6a23c835fd4c8196b01bb11a4b8b484fa4fc35a
1464	1	lils	lils	n	season (quarter of the year)	1	f	vulgar	87adca1ee790dfb4e6d1155763cfb19c02cb5eff
1465	1	lils mbok	lils ᵐbok	n	winter	1	t	vulgar	7175eaa60fa2afe36bff181a8a9060a50d5b0845
1466	1	lilts	lilʦ	n	lid	1	f	vulgar	14fa86530cfac65950c1682d3103e890dc24c7dd
1467	1	lilts mbamb	lilʦ ᵐbaᵐb	n	eyelid	1	t	vulgar	c2e40f67b4df8b7ae321883b42ecf62c2948c7fa
1468	1	limb	liᵐb	n	autumn	1	f	vulgar	3fe615c7f836b976c0fe14ae4371066da5567826
1469	1	lind	liⁿd	v	erase	1	f	vulgar	fa1e50daa8f5b35ddf62df33c687c25a7477d1c0
1470	1	linkh	linx	n	prison; jail	2	f	vulgar	075ef32a8431db7340d0d4315ceba237e9bfaaae
1471	1	linkhulch	ˈlinxulʧ	n	prisoner	1	t	vulgar	7a8cf81879f067330c10073128b29d6737530c4f
1472	1	linpo	ˈlinpo	n	clan; kin	2	f	vulgar	654a4e4fa24f6edae3afbef729d5e39a6b2c2b4b
1473	1	lins	lins	n	syrup	1	f	vulgar	a3366ddc21a0f334f5cf17cf30b1e4ac684afe3b
1474	1	lis	lis	n	son	1	f	vulgar	a11d1971347feeaf10a77ec2f8eaf28fe5253e5d
1475	1	lisatta	liˈsatta	n	plant; shrub	2	f	vulgar	bb240a4c76e032db17562dd8568a0fcd1166aac2
1476	1	lisi	ˈlisi	n	lord	1	f	vulgar	914b6e81746d0975c6d418686c42033b0039e144
1477	1	lisk	lisk	v	increase; expand; extend; stretch; exacerbate	5	f	vulgar	f3b6ab42842e113d273617119e65a41581274d9e
1478	1	list	list	conj	although; though	2	f	vulgar	7dc29b968cd27f53fb92fd90850dc8ac3deafb4e
1479	1	litn	litn	n	failure	1	f	vulgar	1536fa0af4b7fd89af62188ec51d029ec1990211
1480	1	litnots	ˈlitnoʦ	v	fail	1	t	vulgar	0d7b0108fc611da58fc80c53bf3b75dff363d3be
1481	1	lits	liʦ	conj	unless	1	f	vulgar	32e75d65766532b4ba2db086910cadf4b263e7b0
1482	1	litsa	ˈliʦa	v	must; have to	2	f	vulgar	8f976904a0158c0f088732915fb90c6078fb4925
1483	1	litsu	ˈliʦu	v	enter	1	f	vulgar	ba2ed27294f534778ce37017f5f35e052877e179
1484	1	liwpo	ˈliwpo	n	suitcase	1	f	vulgar	9e02e9fd6555b9dcb9d113ab126d94ae6b4ade85
1485	1	liws	liws	v	walk	1	f	vulgar	3a53950a5e27c2b0d2411e8b28f121cf0f9caadc
1486	1	liwtoch	ˈliwtoʧ	v	mold	1	f	vulgar	af04cdf54c0df0f1c88707c8d84b4d690e6cff82
1487	1	liwtok	ˈliwtok	n	dawn	1	f	vulgar	68d611e22392d0bb741fa5f5ac520b37fc3e689c
1488	1	lo	lo	adj	other	1	f	vulgar	b8aa75de7abdc2411962c3d0f788b94f18db6e3d
1489	1	lo	lo	det	our	1	f	vulgar	23aa936a4cf6651f6a6455a2a8dfc8efc7a869e9
1490	1	loadyol	loˈadjol	n	hell	1	f	vulgar	e8fac65269ee9f2865a83a7505cde88fb11d3ec1
1491	1	lob	lob	n	lap	1	f	vulgar	951641b3f7825b0f1a0aa56a23cd40bc287153a8
1492	1	lochuye	loˈʧuje	n	horse	1	f	vulgar	1a6d59cc9a1999bfe23c01087f8e815116881819
1493	1	lodukhi	loˈduxi	adv	when	1	f	vulgar	e07dfd0732c13bded56e26d161141f221112e9ca
1494	1	log	log	n	tax; tariff	2	f	vulgar	5fb80673ec0ac618eb937bbaea2f53418697b616
1495	1	lohats	ˈlohaʦ	n	mural	1	f	vulgar	e7b6a07281c353e972d1628b88f0f817078792ea
1496	1	lohwa	ˈlohwa	v	bow (greet)	1	f	vulgar	a8acf11e57331dec2b6a4dcf16f07ae863bfd620
1497	1	lok	lok	n	switch	1	f	vulgar	8fe449ea5c6799a762eaa18a408ce81ad2613f52
1498	1	lokh	lox	n	coincidence	1	f	vulgar	42a7eda9554ba6918d167be393fd47ea213d3b3a
1499	1	lokho	ˈloxo	v	sneeze	1	f	vulgar	b55ce48128a078834e003663a28b86b8f7dbf98f
1500	1	lokhsa	ˈloxsa	n	basement; cellar	2	f	vulgar	8cff85925e343cf3dd4273d7e25741f478e775fd
1501	1	lokne	ˈlokne	v	whistle	1	f	vulgar	47886e93a56f7f4cacb28d8fe05789b3905a2a6a
1502	1	lola	ˈlola	n	lounge; couch; sofa	3	f	vulgar	e60316098a45f44d7bbf62788bda88f2b32abd30
1503	1	lold	lold	v	flirt	1	f	vulgar	0f9ad652aa3dfdf95cdc2ba8a8f6dea6edbca360
1504	1	loldi	ˈloldi	adj	flirtatious	1	t	vulgar	4ba5fbf9cc281df9eccdff346856a8516776f791
1505	1	lolo	ˈlolo	n	copper; bronze	2	f	vulgar	462f0376aaa346448f594d4f8e5935cffbf3dd7f
1506	1	lols	lols	n	reptile	1	f	vulgar	c77e640154398ea4806bc58e48b9ac73b383adcd
1507	1	lolt	lolt	adj	massive; enormous	2	f	vulgar	eae5899ca0981f1c8811819570b2c220ba3e88af
1508	1	loltse	ˈlolʦe	n	pirate	1	f	vulgar	7c8eb06cd23a243d96408a0f2a1a840a635e1a5e
1509	1	lomb	loᵐb	n	camel	1	f	vulgar	443c27506c880f2a5ce72765c7e0cef792760f95
1510	1	lonchu	ˈlonʧu	v	emphasize	1	f	vulgar	e47f78388e3147f8761ccae98b29a17dc1825f55
1511	1	long	loᵑg	n	transport	1	f	vulgar	cc6ac614238a292032a4142993d71ca2b9d27a34
1512	1	lons	lons	v	skip; hop; skim	3	f	vulgar	2f86c4242a82ecbf26894a97504a82a6e61c731e
1513	1	lonw	lonw	v	scratch; scrape; rub; scoop	4	f	vulgar	ff8ffcbde609aa64ad2f89606a3967b9ef134504
1514	1	lopwa	ˈlopwa	n	widow	1	f	vulgar	6d4984adfd8626e796b2d034c2b0b90cc7dff820
1515	1	lopyo	ˈlopjo	v	light; illuminate; shine	3	f	vulgar	c605d977a8f341432202fa650ff1b19704cf98f5
1516	1	los	los	n	heritage	1	f	vulgar	51faea819be6536bed858758af45b8830085a3a2
1517	1	losk	losk	n	carpet	1	f	vulgar	1b26f7fcaf221913f21e2bcc7f526e6451254a5e
1518	1	lotn	lotn	v	prowl; lurk	2	f	vulgar	9d759abf73899064917bb1757f3e8b2fb4e82556
1519	1	lots	loʦ	n	animal; creature	2	f	vulgar	8c83c03950094075ee842e9fbfeebb028418ca9b
1520	1	lotsa	ˈloʦa	n	dam	1	f	vulgar	42bdb6e01d44c2df24d2a8802ba2ae8dab216a49
1521	1	lowal	ˈlowal	n	opening	1	f	vulgar	9204839996a0e410752e0643e1f2a1c801ac9934
1522	1	lowalots	loˈwaloʦ	v	open	1	t	vulgar	5739d8b1b6f4d8ab1d8b63f4aa9ad657e9cd51d3
1523	1	lowch	lowʧ	n	pumpkin	1	f	vulgar	afcae1628e679b5db098f508bedac2a6472f300e
1524	1	lows	lows	v	drive; steer	2	f	vulgar	2872e312bfca8f35d6e87630ca3a6f7cc8cb9663
1525	1	lowsulch	ˈlowsulʧ	n	driver	1	t	vulgar	d5980f3c21162728a25dd41aa5e22a6183c32efd
1526	1	loyl	lojl	n	knife	1	f	vulgar	6d10dfcb9f90a5261ae00a7e41581ce21ecdcd3a
1527	1	lu	lu	prep	with (using)	1	f	vulgar	4c4e6461fef1662853e9fa4fd32988e971c017f1
1528	1	lub	lub	v	buy; purchase; shop	3	f	vulgar	788cbcf82798ac8fd04c7ceb7f8c10ceae25e6f6
1529	1	lub uknok	lub ˈuknok	n	cafe	1	t	vulgar	79aee81a4ef8d4475a2232b89abdf735d3de7033
1530	1	lubsos	ˈlubsos	n	poison	1	f	vulgar	f0c5e9978af094c9f2cfed62c20685749554dae4
1531	1	luch	luʧ	n	bat (club)	1	f	vulgar	bb571cc834fa9a1fdfa28c2e9443365f74abfb93
1532	1	lucha	ˈluʧa	n	bargain	1	f	vulgar	789bf12e4a4ec0b3b5ad3290fe04460440cb9145
1533	1	luchsu	ˈluʧsu	n	violin	1	f	vulgar	405410d1057f7614ecca301bfc77153cc8dd8dbc
1534	1	lud	lud	n	idiot; fool	2	f	vulgar	6c5a83a26167e7e55a078c57e70ac08fc2a8b03c
1535	1	lug	lug	conj	even	1	f	vulgar	8f5997fb1a86c718e66ddf6c2928911bfc83906f
1536	1	lugholch	ˈlugholʧ	n	pan; saucepan	2	f	vulgar	ff18475ec34cce4af390b86185b2adf50a3a14bc
1537	1	luhalt	ˈluhalt	n	porch; veranda; terrace	3	f	vulgar	91f361643865c0b83339524140be16d9d86debf3
1538	1	luho	ˈluho	adj	vague; ambiguous	2	f	vulgar	8fda96d1cb376b5c22e1567f3b01126f079f13d4
1539	1	luhwu	ˈluhwu	n	turtle	1	f	vulgar	56a5b63acb10ba7b1b38991b0e5df88026bfc352
1540	1	luk	luk	n	skin	1	f	vulgar	ff505c9584f79b641e6905b6a4b9d41b7752e48d
1541	1	lukag	ˈlukag	v	summon	1	f	vulgar	2f1ed5ffdea650548f9ced0b532eeefed5ea388d
1542	1	lukhe	ˈluxe	v	poise	1	f	vulgar	dfe9edae4942d3d314bd82c8621339818905b345
1543	1	lulb	lulb	adj	thick; fat; dense	3	f	vulgar	1cbc128cec5fc1b3f8072ee1cb8481e63ba1fe62
1544	1	lulch	lulʧ	n	cove	1	f	vulgar	26fe50bc26876e461d8b4138e6ac2928bb0b37e6
1545	1	lunge	ˈluᵑge	n	default	1	f	vulgar	d6c2cf0da989ed003c58dbb7f02de870c580a910
1546	1	luni	ˈluni	n	overdose	1	f	vulgar	07d668291e9dd3b4e1ef479411a42a0f20f712d0
1547	1	lunnins	ˈlunnins	n	scandal	1	f	vulgar	3b13e975c55a67a9119854329eb77623a8d39c71
1548	1	lupkepni	lupˈkepni	n	challenge	1	f	vulgar	d7dab21f573d596240ee857704c84bfab7fcf4fd
1549	1	lus	lus	v	give; donate; present; introduce; supply; permit	6	f	vulgar	881dbf54a759cebf86adf69187fcba4b495380da
1551	1	lutdimb	ˈlutdiᵐb	n	team	1	f	vulgar	3425b58dbd24709a30a84a32ce30e8c7a3e71cb9
1552	1	lutn	lutn	v	slash	1	f	vulgar	71a5d98ab4691b5e3a094dff2a9d671e9cd96d7c
1553	1	luts	luʦ	n	cabinet; drawer	2	f	vulgar	94857b2c0ff80e9f3cc2671c3b3a4d44475d65b8
1554	1	mba	ᵐba	v	should	1	f	vulgar	3c92aeb3e285562fe03d889bc0035beff4b96ad7
1555	1	mbabn	ᵐbabn	v	complete; achieve; accomplish	3	f	vulgar	bfb8884b7d5e319b00ef240c692d335a308719c5
1556	1	mbabob	ˈᵐbabob	n	stereotype	1	f	vulgar	9f38294a3e5f14f5afa309b17e3a9cd91acc8317
1557	1	mbachnambilch	ᵐbaʧˈnaᵐbilʧ	v	inspire; influence; arouse; encourage	4	f	vulgar	a78107c5555ac6346645e784bacae28527e48b00
1558	1	mbad	ᵐbad	adj	clear; transparent	2	f	vulgar	ae8ddf23258bbd7a5c05365d4812c2c0ea86a175
1559	1	mbada	ˈᵐbada	n	leaf; sheet; foliage	3	f	vulgar	af509d5635bfdc74212479e9035624472276b596
1560	1	mbadisk	ˈᵐbadisk	adv	clearly	1	t	vulgar	06ccfbaa15be44e9f7bbf42ee72d2c667dc2f93d
1561	1	mbadn	ᵐbadn	v	gag	1	f	vulgar	c07ed805343cec8faa0d2073e448ae164b24718f
1562	1	mbag	ᵐbag	n	jelly	1	f	vulgar	ce77779df2fa300532ce80c98d50d0a89bb15018
1563	1	mbahko	ˈᵐbahko	v	bloom; blossom; flourish; sprout	4	f	vulgar	2adee3a5595cad0c9d1423b7e9d33a230ea9f28b
1564	1	mbakh	ᵐbax	n	fin (of fish)	1	f	vulgar	5d2cfbfc202708810e9d03af44cee8eb922c9666
1565	1	mbalilp	ˈᵐbalilp	n	sausage	1	f	vulgar	e47faaaa2154446cd95831d18927b028b73f6cc8
1566	1	mball	ᵐball	n	penis	1	f	vulgar	108c343685e616f0985647107f5421f0b62b92fa
1567	1	mbalt	ᵐbalt	n	dome	1	f	vulgar	48e10a5659eead8a878a65d6550b78d1bde8be9f
1568	1	mbaltsu	ˈᵐbalʦu	adv	nowadays	1	f	vulgar	a70cfa85b38415e634d5fa23d6ec7b4daa69205a
1569	1	mbamb	ᵐbaᵐb	n	eye	1	f	vulgar	93fbad4833d2af7117f5285111e4914659da54e8
1570	1	mband	ᵐbaⁿd	adv	again	1	f	vulgar	7b0753fc2e364cf8ead7524d8acc7489becff6eb
1571	1	mbani	ˈᵐbani	adj	big; great (very large)	2	f	vulgar	172472d78155d7a772b5769a8b823b5649003535
1572	1	mbas	ᵐbas	n	issue; concern; problem	3	f	vulgar	d520d357b8e025741b830f1a5fe75e64951cf0e9
1573	1	mbask	ᵐbask	adj	random	1	f	vulgar	42316a23dd8003325910ede451265651832d334b
1574	1	mbast	ᵐbast	v	peek	1	f	vulgar	9cd3a98eac90f22b4c4e831674ae44a35559b69c
1575	1	mbatn	ᵐbatn	adj	radical	1	f	vulgar	15ac74d841428fa3cb9345a7f476fb5689dbcea4
1576	1	mbats	ᵐbaʦ	adj	minor; mere; petty	3	f	vulgar	0082d0e753fec772e24808508ee6deb00bc4e43d
1577	1	mbayk	ᵐbajk	n	fatigue	1	f	vulgar	6df6cfb79460304fdc926db5dcbe8a9aee5a2c14
1578	1	mbe	ᵐbe	prep	over	1	f	vulgar	aaf4f4d7ae6943ac758e8dc887259988a814fd17
1579	1	mbech	ᵐbeʧ	v	oblige; put (cause to be)	2	f	vulgar	2ad142bd4d3366c6f55d850eb15bb7689595e8c5
1580	1	mbechno	ˈᵐbeʧno	adj	corrupt	1	f	vulgar	8388263ef542c501604a8ae380ad282a53cd89f0
1581	1	mbed	ᵐbed	n	amateur; novice	2	f	vulgar	de744bf984ea3e8bb7044f751921b6824bd54d30
1582	1	mbedn	ᵐbedn	n	total; sum	2	f	vulgar	7916015d085d9c1e3da52049924a7d41df7f0cd1
1583	1	mbeg	ᵐbeg	v	swing; rock (move back and forth); wave (salutation)	3	f	vulgar	26f18ec2d66cdc9b4eb7897468a9f5265bc23e67
1584	1	mbegyi	ˈᵐbegji	n	slice	1	f	vulgar	b4798691b1e2e9e1282a6e948c5cfa8c3cef4714
1585	1	mbek	ᵐbek	v	speculate; wonder	2	f	vulgar	bde6cfd14c8bebc2badedbd807f7f5b6fdb0d781
1586	1	mbeke	ˈᵐbeke	v	drag; tow; draw	3	f	vulgar	de47474164686cc80ba163589e22d08f74dade6a
1587	1	mbel	ᵐbel	n	flake	1	f	vulgar	c437c6ea499a19deeaaaaa93085c9df3f1b90dcf
1588	1	mbelch	ᵐbelʧ	adv	maybe; perhaps	2	f	vulgar	67f60ed43bd2fd725bc8b9373619967d63ea5a1a
1589	1	mbeli	ˈᵐbeli	adj	skinny	1	f	vulgar	df9f7a2772d49587f29625f083a20e98eded6ff2
1590	1	mbemb	ᵐbeᵐb	n	crumb	1	f	vulgar	f0a07207efde2293da35cc60b0f50775da38fcf3
1591	1	mbend	ᵐbeⁿd	n	price; fee; salary	3	f	vulgar	fe1e5af4623e7d61228924ab1d327081d377735c
1592	1	mbendi	ˈᵐbeⁿdi	n	lace	1	f	vulgar	0c6542e165f00d3d4aa17116bc83ea48e5d3a16c
1593	1	mbenho	ˈᵐbenho	n	wedding	1	f	vulgar	e7401dc216ca1f3b245323dc0ff5e8f7f46a59bd
1594	1	mbepa	ˈᵐbepa	n	medicine	1	f	vulgar	6ccdba32542413d9332f62251a6cd7cd6d669b54
1595	1	mbepauyt	ᵐbeˈpaujt	adj	medical	1	t	vulgar	fea5e99cf22aec3f4664f2d56d3c1113ac01807a
1596	1	mbepwikh	ˈᵐbepwix	n	hair (of head); hair (of body)	2	f	vulgar	825ee3217ea84c74de7992c2ac136b5b516ed83b
1597	1	mbepwikh mbamb	ˈᵐbepwix ᵐbaᵐb	n	eyelash	1	t	vulgar	c6132f8bc7c98acec766eac96f28e57ef1e64557
1598	1	mbes	ᵐbes	prep	per; for each	2	f	vulgar	5a87881ee1c882dc7d804206b5b49215c910389b
1599	1	mbesk	ᵐbesk	n	gate; exit; port	3	f	vulgar	534e8d724079c6e8ffcc1fc6bcf47e5f9622a8ff
1600	1	mbets	ᵐbeʦ	adj	imminent; pending	2	f	vulgar	64f61cd774e2154f60f43a460d1227ab90be25d5
1601	1	mbetslu	ˈᵐbeʦlu	adj	confidential	1	f	vulgar	dbde0d858ff449c7e06bf9b691578d659704aa6f
1602	1	mbews	ᵐbews	v	drift; sail; navigate	3	f	vulgar	df1e6c701e4fbe1645396a60c9c4f1d0a54892a8
1603	1	mbewsulch	ˈᵐbewsulʧ	n	sailor	1	t	vulgar	098eef6ad0d0912196e29c96d9eac38ca9bab927
1604	1	mbewtidn	ˈᵐbewtidn	v	repeat; replicate	2	f	vulgar	b1d99c36381d1504b3a7ab7bbfd3706cb033332d
1605	1	mbeyk	ᵐbejk	v	clip; snip; trim	3	f	vulgar	8442dd130450566fa36dd33f377b7396b4729750
1606	1	mbi	ᵐbi	num	five	1	f	vulgar	e7a9017df6deefb36fd9aae45a369982bca62e88
1607	1	mbibn	ᵐbibn	v	damage; impair	2	f	vulgar	984d5fa5f9721fee9951a62ca00e02cb9e25d8b8
1608	1	mbibnik	ˈᵐbibnik	n	damage	1	t	vulgar	899e9c94f694790f9eca7695b29964b798c011ba
1609	1	mbich	ᵐbiʧ	n	customer; patron	2	f	vulgar	f45d6042e2a27e9d15323924f55dfe4e28e295a0
1610	1	mbid	ᵐbid	n	weapon	1	f	vulgar	d6fc0ed654064369b696d79a45e0a8a298ccd57b
1611	1	mbidn	ᵐbidn	n	frog	1	f	vulgar	067eb07a072d8226484df7593a55994e8aa19dad
1612	1	mbiduk	ˈᵐbiduk	n	armory	1	t	vulgar	f6021d23ed2eef99b85f2d0b2a2e12eb133d5930
1613	1	mbihwi	ˈᵐbihwi	v	ache	1	f	vulgar	49b551a3d6c1521514fb44929e817dbadc973855
1614	1	mbik	ᵐbik	n	crisis; catastrophe	2	f	vulgar	65f33e6726e1a19de1de600ef47b0ee79251990e
1615	1	mbikhsa	ˈᵐbixsa	v	run	1	f	vulgar	4ce1089a2a0aec0b659826b882658dfbd286f47e
1616	1	mbikhsalch	ˈᵐbixsalʧ	n	runner	1	t	vulgar	f7741b398391e2622cb741bb68cf7fc31a5e547f
1617	1	mbikhse	ˈᵐbixse	adj	arrogant	1	f	vulgar	86c6a2662660eff1d7dfa22719701a5ecc173185
1618	1	mbiki	ˈᵐbiki	n	couple	1	f	vulgar	810b35c111ec94b56c7ace70d21441d86dc53cd4
1619	1	mbil	ᵐbil	prep	to; towards	2	f	vulgar	ad4d320ff2c13fc413ae437923527618d1fc611d
1620	1	mbilb	ᵐbilb	n	oyster	1	f	vulgar	1a2c4c1c3a69d3e5f3bc4544ead84de39845beea
1621	1	mbilkh	ᵐbilx	v	encounter	1	f	vulgar	6a24121e773c10b093cedb2df17a6715ba021c42
1622	1	mbilp	ᵐbilp	n	canyon	1	f	vulgar	9cbd8d2a53c273bbe0fa1f92a1f7380ea9be3d42
1623	1	mbilt	ᵐbilt	v	move; come	2	f	vulgar	4b77b4a303d556c94627dd8c2ee81f23c19235bd
1624	1	mbilts	ᵐbilʦ	v	graduate	1	f	vulgar	bc6fdd18e452b887f727990534f04ec464efeb41
1625	1	mbinduns	ˈᵐbinduns	n	wrinkle; crease	2	f	vulgar	47f6da26143da84a85bed3809b841740bd07d0cb
1626	1	mbing	ᵐbiᵑg	adj	short; low	2	f	vulgar	8b8ab3ca97a776a37bfa82249822bd4b645d45fd
1627	1	mbinkh	ᵐbinx	adj	ready	1	f	vulgar	ceaa20518bf427ccc5c0ce80c35cbb9e9d21ae10
1628	1	mbinneweb	ᵐbinˈneweb	n	strength	1	f	vulgar	59cdda99354d413fb91da84638882ec38f625509
1629	1	mbinno	ˈᵐbinno	n	capital (city)	1	f	vulgar	d66b543e228f4b25e53ea51cb84fce4f57217b9b
1630	1	mbinwu	ˈᵐbinwu	adj	flat	1	f	vulgar	2461fd28ae647dafcef4a41ddb55fa5c592f3586
1631	1	mbinyust	ˈᵐbinjust	n	dictator	1	f	vulgar	e9cda0298bb9991170d328903da204972809efca
1632	1	mbis	ᵐbis	n	health	1	f	vulgar	ce1866971d8d1411d82048edc9b25021c762b232
1633	1	mbitki	ˈᵐbitki	n	record (written account); contract	2	f	vulgar	066c7a00d0bf39f7b4720f99e049c5a8b85205c7
1634	1	mbitkiots	ᵐbitˈkioʦ	v	record	1	t	vulgar	0ebd7b907633d962699716476741d03c21aed6d2
1635	1	mbitn	ᵐbitn	n	bottle	1	f	vulgar	836aa4b95d9046648db7880b30f5741ba9258370
1636	1	mbits	ᵐbiʦ	n	crown	1	f	vulgar	48a87f7b4afdbe983506d44f93288d39ebf3680f
1637	1	mbiunimb	ᵐbiˈuniᵐb	n	anchor	1	f	vulgar	1811966e0fb738f2a06ff6dbb0dd2268c0a9c886
1638	1	mbiwch	ᵐbiwʧ	n	cabin; hut	2	f	vulgar	118c81813f9e178c3e38fbbd3931cc5b50c20c92
1639	1	mbiwi	ˈᵐbiwi	n	rib	1	f	vulgar	4a852840d36c4c65284af5ab65bb7bb4c9c2625d
1640	1	mbiws	ᵐbiws	v	frustrate	1	f	vulgar	394d1b47078c01b934c4a6446c8debc57e992a46
1641	1	mbiwta	ˈᵐbiwta	n	capsule	1	f	vulgar	f68886bf65c52e520219883a212cbcea751cee7a
1642	1	mbo	ᵐbo	v	want; require; oblige; desire; crave; wish	6	f	vulgar	99ce4009e9cd0ecc9e46d5cc6fef15c58d9b03bb
1643	1	mbob	ᵐbob	v	lie	1	f	vulgar	4683cf34d5e1cd55f5d0eee4bc23b5e21b72e0fd
1644	1	mbob	ᵐbob	n	lie	1	t	vulgar	0959c6a38729885f9ca1935c1c751be5fd15ba2c
1645	1	mbobulch	ˈᵐbobulʧ	n	liar	1	t	vulgar	1e9dca1ff28cef58581889bb0b044014748f0e5a
1646	1	mbog	ᵐbog	n	slogan	1	f	vulgar	6fe53d5a52dfccde6657ecd6508a75a2851432cb
1647	1	mbogch	ᵐbogʧ	n	dish; plate; bowl; cup; platter	5	f	vulgar	37be1611f0302a7eef2dba55b54723efa0dc6b69
1648	1	mbok	ᵐbok	adj	cold	1	f	vulgar	8610f1b070e5d62ece72d7ef4d6ea0be49783b46
1649	1	mbokhki	ˈᵐboxki	adj	tight; tense; firm; narrow; compact	5	f	vulgar	4f1340158db9ef5b6eadd23e3938861490b55c6d
1650	1	mbokhsanw	ˈᵐboxsanw	n	spell (of magic)	1	f	vulgar	ec3c41c8b9f75158d1ecb0b5d8b0f96fa37787ea
1651	1	mbol	ᵐbol	n	chest	1	f	vulgar	751821efdba77fc6d1141a666828dc091a3c357a
1652	1	mbola	ˈᵐbola	n	chore	1	f	vulgar	a8f136b46a2c7e7f70c6d9f222426513688616b8
1653	1	mbolbapakh	ᵐbolˈbapax	n	laundry	1	f	vulgar	734d8a6f787d54a217dbaa3651e05fa901be2e5b
1654	1	mboll	ᵐboll	v	fight; attack	2	f	vulgar	ba5680eaa3707695494cf876f496daa9fe3f1791
1655	1	mboll	ᵐboll	n	fight	1	t	vulgar	dde0e1801014d68db7ec3dabfa36c8ec10eb10c5
1656	1	mbolob	ˈᵐbolob	n	step (one level of stairs)	1	f	vulgar	ee8f6b40577899d293923073a33e2502a069f0eb
1657	1	mbolp	ᵐbolp	adj	silly; absurd	2	f	vulgar	2a711ea45859bd337c7b64008518609037c43899
1658	1	mbols	ᵐbols	n	den	1	f	vulgar	e61a6be110d942fd24f875eed703133419b50bac
1659	1	mbolts	ᵐbolʦ	v	bite; chew	2	f	vulgar	7ab9172a005c6f30468617293044dc816102ffa8
1660	1	mbomb	ᵐboᵐb	n	zoo	1	f	vulgar	5897185f8f430b3a010071e338f514873303dae5
1661	1	mbond	ᵐboⁿd	n	helmet	1	f	vulgar	974ac7a3d5f0f97ee9b2cf9159b6df5f153a503b
1662	1	mbonhe	ˈᵐbonhe	n	homeland; motherland	2	f	vulgar	0b8ae71fbdc47bfcd8724a012e041886c1b19e19
1663	1	mbonkh	ᵐbonx	n	emotion; affection; passion	3	f	vulgar	8b24dc32693249da7ad353a34d38c523d7117904
1664	1	mbonkh hil	ᵐbonx hil	n	agony	1	t	vulgar	bd618952e052872348f41d5cf4b13f5dc3a3b6d4
1665	1	mbonw	ᵐbonw	n	lyrics	1	f	vulgar	924372805630ff5a85977c111dacd1ae996ea88b
1666	1	mbopkho	ˈᵐbopxo	n	camera	1	f	vulgar	700601daa082e6e80b2a7461ac8f0f19b53d3385
1667	1	mbopkhu	ˈᵐbopxu	n	arsenal	1	f	vulgar	6cf714d9d79ae053a444296d40a53c9d3f3aa05c
1668	1	mbos	ᵐbos	n	kettle	1	f	vulgar	4f245cf7e1b83a4b1e844173d37fb667f0ef367c
1669	1	mbosk	ᵐbosk	n	siege	1	f	vulgar	d215917c548c161de528792f3d1005bfd4fec7f8
1670	1	mbotbe	ˈᵐbotbe	v	substitute	1	f	vulgar	0311dbff1353f82a0d1d1b073097756ad15ac326
1671	1	mbotki	ˈᵐbotki	n	bell	1	f	vulgar	b15c3e7f03247def16b9603af52a6c0a0ff3e86c
1672	1	mbots	ᵐboʦ	n	parsley	1	f	vulgar	02479f4c40ba2df325cc9e0c61cb5cbd4e04f824
1673	1	mbows	ᵐbows	n	reception (of office or hotel)	1	f	vulgar	04e150f2ad1067c793ba97c93c6295d4b92cd4dc
1674	1	mbowts	ᵐbowʦ	n	fashion	1	f	vulgar	b36c0b0acbe156f0c5a0860657c8918289b782ed
1675	1	mboyl	ᵐbojl	n	public	1	f	vulgar	181b0c654c65f288c41fd093e698327d85f0856a
1676	1	mboyt	ᵐbojt	v	wander	1	f	vulgar	541f24e15d146a1266c0e38601e23e781351ff8e
1677	1	mboyu	ˈᵐboju	n	cord	1	f	vulgar	1af395ab28d0bc5924194dee866c81051275a3ff
1678	1	mbu	ᵐbu	v	come; go; arrive; become (change into); get; occur	6	f	vulgar	1934bdba4132c735b44cb317bdef9da58efa730b
1679	1	mbub	ᵐbub	n	leather	1	f	vulgar	02d7958837f880a9aeaabb75d7e37a5074a98bd6
1680	1	mbuch	ᵐbuʧ	v	suspect; estimate	2	f	vulgar	f580f8a711c2e0bbf595f08bcd22e0470c3aeb30
1681	1	mbuchilp	ˈᵐbuʧilp	adj	suspicious	1	t	vulgar	77d5d48f7030888a69d1536cd64b65427b08ebf8
1682	1	mbudn	ᵐbudn	v	clap; pat	2	f	vulgar	f3ed491bc70227b3e17e903479466ecd6d20fdf5
1683	1	mbug	ᵐbug	v	reign	1	f	vulgar	36bda7f7b85f31b465ab261c3c8cee23048701f0
1684	1	mbugch	ᵐbugʧ	v	recover	1	f	vulgar	045160fee48325f16eaa051938091bd0a17bb385
1685	1	mbugda	ˈᵐbugda	v	haunt	1	f	vulgar	1ea50ae4c3aeee594db0ea2d6f50eab3f34d407d
1686	1	mbuk	ᵐbuk	n	monster; beast	2	f	vulgar	a5115e51d87269976036bc2d299b901dc309f18d
1687	1	mbulb	ᵐbulb	v	ask (inquire); ask (request)	2	f	vulgar	398215209cfe3b4263911c48b0c1dea3c61dfb34
1688	1	mbull	ᵐbull	n	tire	1	f	vulgar	5e7c9c48fd24a68a33b0f636c1e76a466248743a
1689	1	mbuls	ᵐbuls	n	hose	1	f	vulgar	da8f15449366cb8507dd25e9187c229c1d0414c1
1690	1	mbumb	ᵐbuᵐb	n	loop	1	f	vulgar	ecf2cd8cf51bad539529ea30b593b53881efb690
1691	1	mbund	ᵐbuⁿd	v	whisper	1	f	vulgar	57d9e771f90786479f6e1a93e5d1dd907515c218
1692	1	mbung	ᵐbuᵑg	v	surrender; give up	2	f	vulgar	b41fd9199a2ff4f791f95fd625ee266b1abc913a
1693	1	mbuptu	ˈᵐbuptu	n	merchandise	1	f	vulgar	4cc08bd532eb139370395716e39191ce94aef958
1694	1	mbus	ᵐbus	v	lay	1	f	vulgar	35513d3278d5e2b5f74fa0cf1cf97b3ee5bf940f
1695	1	mbusk	ᵐbusk	adj	comic	1	f	vulgar	6bed637992b19b03775174fc7ca8c6933d567ab8
1696	1	mbuts	ᵐbuʦ	n	load	1	f	vulgar	aa8f5ace7a5e5828f9ebce9a43b58093fc6c9e2c
1697	1	mbuyi	ˈᵐbuji	v	dive	1	f	vulgar	598fa4e1058a3c7387a95cf9a10d77108890c37c
1698	1	mbuylo	ˈᵐbujlo	v	obey	1	f	vulgar	c2ef06538c5ce755dc0ebe90a1a89564ee123d59
1699	1	na	na	det	many	1	f	vulgar	61901149eb0d6903959dbb7d7dcbcb500d7c1dab
1700	1	nab	nab	v	play (have fun); compete	2	f	vulgar	8888a8968b6cc083f9f6d725c9480ec28d108796
1701	1	nable	ˈnable	n	venue	1	f	vulgar	53439d11a8396a91a0e7c72272121d2efa5fc601
1702	1	nabulch	ˈnabulʧ	n	player	1	t	vulgar	2a163139bebd2f3bcdeda6070f5cf6123ac248f3
1703	1	nad	nad	num	eight	1	f	vulgar	a8a56fc2129840466dc8fb71a69cb6460f227967
1704	1	nadn	nadn	n	analogy	1	f	vulgar	0de38c70857f3198ccf9ae8cc991f29f9b8d6b25
1705	1	nag	nag	v	tangle	1	f	vulgar	005fd4fd716cbb9edee59205c9fc14595a0846d3
1706	1	nagya	ˈnagja	adj	sole; lone	2	f	vulgar	adb3d2e7814f8858f3bf482c250d13b53cd390d0
1707	1	nak	nak	n	sky; space (beyond Earth); darling	3	f	vulgar	667b65d60db96287cc936bc4f1e68d730d7537c4
1708	1	nakaka	naˈkaka	n	cage; crate; prison; jail	4	f	vulgar	aaaed212332b1073753e76dd4f5dcf7dea2b02f9
1709	1	nakh	nax	n	cave; tomb	2	f	vulgar	243667824810c1165f60fb131c3100b259e4f474
1710	1	nakha	ˈnaxa	n	goat	1	f	vulgar	532fcfe8b411062c0d6b342fabe28a3e8607d939
1711	1	nakida	naˈkida	n	honey; darling	2	f	vulgar	53c69643aac483cfaf41cf54d68653fa2ab5428e
1712	1	nal	nal	adj	middle	1	f	vulgar	e526478b0aaec5fec6f1fed1505f2ffda777ad26
1713	1	nalch	nalʧ	adj	alternate	1	f	vulgar	74a40d3e3a4d8dab7d413036e6742d08bf868f78
1714	1	nals	nals	v	squat; crouch; lurk	3	f	vulgar	98046253268cb14077961334ec3762ce430ed677
1715	1	nand	naⁿd	n	shit	1	f	vulgar	942699b946ba370689aee84d55cb74dbea8d7b94
1716	1	nang	naᵑg	v	read	1	f	vulgar	89f891038062e107b9c32fd4bf7e36d8ab5a8211
1717	1	nankh	nanx	n	barrel; cylinder	2	f	vulgar	a67a7f6856b2b36adc2ca309f1e7ccd818196e05
1718	1	nans	nans	n	screw	1	f	vulgar	0fa7545bf112127d803379969c3d6f816f9df6fa
1719	1	nanw	nanw	v	suffocate	1	f	vulgar	1422a7ddfc1aaeeaffaa4dbf4a92ec246959f77f
1720	1	napka	ˈnapka	n	witness	1	f	vulgar	d60623c6455bbc08ea35faae983ea62630d760d7
1721	1	napo	ˈnapo	n	bucket; tub; basin; reservoir	4	f	vulgar	0f17d8772418f13eef548eeeb0eefff77a16be99
1722	1	napulb	ˈnapulb	adj	funny	1	f	vulgar	5de15a39f982236750fde5b16d616d52a470382c
1723	1	nast	nast	v	sneak; creep; lurk	3	f	vulgar	5786ef0088a29ef336d4120ecd039278a3b1d13a
1724	1	naswa	ˈnaswa	v	provoke; exacerbate	2	f	vulgar	83e485f38b2ab759126d8ef60a631b4d97233018
1725	1	natkhik	ˈnatxik	n	gender	1	f	vulgar	48c562857f5047d46e4935a363ecd41867465bc1
1726	1	natn	natn	adj	beautiful; pretty	2	f	vulgar	c8a486ccf28df7d8926a6391a054f5c36c3471c7
1727	1	natte	ˈnatte	adj	spare	1	f	vulgar	96fa580705520742e7d80e354556761e3ba8453e
1728	1	natyi	ˈnatji	n	girl	1	f	vulgar	22c8837b84c82dd1b19d6d51693ce15c119e7c9b
1729	1	natyilt	ˈnatjilt	n	rust	1	f	vulgar	6f937a420c40cc716c1f9e38b2a593cd92e6732d
1730	1	nayl	najl	n	fluid	1	f	vulgar	72ba81a23bf68c3dca418caedec2fc0caf450ffb
1731	1	nayt	najt	n	ash	1	f	vulgar	0eac7f1095878296d9cfed71da9c2e9dd620ff3e
1732	1	naytisu	najˈtisu	adj	custom	1	f	vulgar	0e3bd40ba3f43913d711ec2c730d26eaf9d03b23
1733	1	nda	ⁿda	v	call (request the attendance of)	1	f	vulgar	277eaff8a4dbce6c85b520a49bff82f63e34c3d7
1734	1	ndab	ⁿdab	adv	actually	1	f	vulgar	603a1750484be6e9b462fa21351c28168eea7b3c
1735	1	ndach	ⁿdaʧ	adj	spontaneous	1	f	vulgar	a526b71a935d4e9acee073ee8da962fd1969498c
1736	1	ndacho	ˈⁿdaʧo	n	coffin	1	f	vulgar	0556d89a00297db5ab56fba0c5fa070189d3a395
1737	1	ndachu	ˈⁿdaʧu	v	scare; frighten	2	f	vulgar	a60ffc88c456b90e77f58ba5802e5d58c1831bd2
1738	1	ndad	ⁿdad	adj	simple; poor	2	f	vulgar	68679d596989bdf6d04b090abd0685d2288c7fa9
1739	1	ndadisk	ˈⁿdadisk	adv	simply	1	t	vulgar	5f7143323cf928d6f7980920aa9fff9ce019641d
1740	1	ndadn	ⁿdadn	adv	together	1	f	vulgar	6e5daceeb4c143b939ebbf9352f5d58ec21d4579
1741	1	ndadyas	ˈⁿdadjas	v	chase	1	f	vulgar	4ed1891fb5a6e17d139a3cde2d1df5c1797c0765
1742	1	ndag	ⁿdag	n	nursery	1	f	vulgar	aa17960c18b191b9dfb21e200ec74ef7ddc517d3
1743	1	ndagch	ⁿdagʧ	n	brain; wit	2	f	vulgar	c8b0cfa4bff7e5c680a63cc476d22f25ede60b73
1744	1	ndaha	ˈⁿdaha	v	capture; seize	2	f	vulgar	705f6c2fa958ba261bfd1ecfb67f07e26027df17
1745	1	ndahi	ˈⁿdahi	n	pear	1	f	vulgar	dc7c38fabd03890c30ad3fa65f17f9c911694ce9
1746	1	ndak	ⁿdak	n	tunnel	1	f	vulgar	089e0c004088da3746c624e9f15e835e767e7502
1747	1	ndakha	ˈⁿdaxa	v	cull	1	f	vulgar	afa427d5fdc9d219e7810a50bd0ce119a8fffaff
1748	1	ndakne	ˈⁿdakne	n	sketch	1	f	vulgar	7f16e52a95d256af4b288d4218d4598fa9e169fb
1749	1	ndal	ⁿdal	v	bow	1	f	vulgar	67b6c4b7e3b0025646c306e0ad0074489fb57c4e
1750	1	ndalch	ⁿdalʧ	v	invade	1	f	vulgar	c9ea6121f5d78f4ab9dfaf9675374b72b8e876e7
1751	1	ndall	ⁿdall	v	wink	1	f	vulgar	0a4c4663bdfb7881968862f67010814dc543294f
1752	1	ndalp	ⁿdalp	n	technology	1	f	vulgar	ba168a6b6c6550e8ddd1f7f586a1d33930c8a4f9
1753	1	ndalpuyt	ˈⁿdalpujt	adj	technological	1	t	vulgar	0e32bba8b721cfa411decdd005cb0b3ed928471b
1754	1	ndaltses	ˈⁿdalʦes	n	fiber	1	f	vulgar	d8e40b0cf9fc10744f531533d112ba2c108ead7e
1755	1	ndamb	ⁿdaᵐb	n	grandfather	1	f	vulgar	401734739e8336a4c1331b849b893466fa013baf
1756	1	ndambo	ˈⁿdaᵐbo	adj	sensible	1	f	vulgar	2a32ee72a8c65ae48910304f80688d7defa15ffe
1757	1	ndand	ⁿdaⁿd	n	rubber	1	f	vulgar	59115a899090063a026530e3d31ca7d946d4b8ff
1758	1	ndang	ⁿdaᵑg	v	demand; impose	2	f	vulgar	4de7d61c5696983fdd4acf04c18f157f7c3a1d79
1759	1	ndani	ˈⁿdani	n	lightning	1	f	vulgar	a3e65312ced1e14238cd186c0a4aa286d10f354a
1760	1	ndanno	ˈⁿdanno	adv	therefore; thus	2	f	vulgar	8a50bcf2027ac36573d18b46c642c1dd9e124298
1761	1	ndans	ⁿdans	n	block; cube	2	f	vulgar	0027598f333a834abff443db348ac435180d8a36
1762	1	ndanw	ⁿdanw	v	arrange; organize	2	f	vulgar	0f629744c439009b57f7b8769e71e6827dc1cf33
1763	1	ndanwik	ˈⁿdanwik	n	organization	1	t	vulgar	90d74ef392c7ec44c52f361cfabcb5310567ef64
1764	1	ndas	ⁿdas	n	area; region	2	f	vulgar	24d2c29dd0c3666ae54a4dc799feb45ce38a3bd3
1765	1	ndask	ⁿdask	n	sense	1	f	vulgar	8c64d4f3a5871c2a2d48c543859c1b51f7da9c04
1766	1	ndatn	ⁿdatn	adj	keen	1	f	vulgar	e09c2a8f7ee63305c0f36073b035effb56dfc158
1767	1	ndawpi	ˈⁿdawpi	n	program	1	f	vulgar	84e57f8d8588552ec3605d39fb172e5d89b6d84a
1768	1	ndaws	ⁿdaws	v	panic	1	f	vulgar	48aaaa1e9b5ab15f5d4949fd4286ab5983a40b51
1769	1	ndayl	ⁿdajl	n	origin; root	2	f	vulgar	08f74f63b68369d0c6adffd6156eb27f39dcf89b
1770	1	nde	ⁿde	adv	not	1	f	vulgar	fc763e43478500e741f25c2f1b0faadc96efa9ea
1771	1	ndeb	ⁿdeb	n	courtesy	1	f	vulgar	f669fc3dc8c79bd920f09d08569092c8cc618811
1772	1	ndebe	ˈⁿdebe	adj	obese	1	f	vulgar	7909a4d874bf7c922670e9ff1f5f368e01f2a5f3
1773	1	ndebsa	ˈⁿdebsa	n	moon	1	f	vulgar	cae90a0871f45bf62446d2d94b30ee804e2f3c7e
1774	1	ndechnews	ˈⁿdeʧnews	v	massage	1	f	vulgar	38759cb87746ed56f0a02f161b01b2e251b6663c
1775	1	nded	ⁿded	n	elf	1	f	vulgar	e3fdc772744957864fe4c35e1bee7cfe20e11241
1776	1	ndedi	ˈⁿdedi	n	project	1	f	vulgar	55c98a30746e28eeacf76498818ff608d62f7d23
1777	1	ndedn	ⁿdedn	n	car	1	f	vulgar	899bb8b97076b4dfc88d032c8e185b7e92ce895a
1778	1	ndek	ⁿdek	v	promise; assure	2	f	vulgar	f5163c542c4b78f6811fc50a7f37e9ceef11df6a
1779	1	ndeka	ˈⁿdeka	n	orbit	1	f	vulgar	47f57c54d7609c9a4b97a74cac310aebeeec68d3
1780	1	ndekis	ˈⁿdekis	n	head	1	f	vulgar	b266ab8de3e698e44084a526b5ec2cd123b9f5e1
1781	1	ndekis	ˈⁿdekis	n	leader	1	t	vulgar	8b57c0fd2439765a29974f0c3d1131b6bf3c9f0b
1782	1	ndekis golt	ˈⁿdekis golt	n	skull	1	t	vulgar	e1f7dfa3ea1f3d45846a0f54361273d8653aa5b6
1783	1	ndekod	ˈⁿdekod	n	trip	1	f	vulgar	0b8dbbccc5c3ffd0abef3ac16f2e63291d4681aa
1784	1	ndel	ⁿdel	v	discourage; inhibit; deter	3	f	vulgar	531a677097354faed95f4181137ead57f6d6991a
1785	1	ndelha	ˈⁿdelha	v	seduce; lure; tempt	3	f	vulgar	5e930b20710ca703b94c06fe3915801f5e2d86f9
1786	1	ndelkh	ⁿdelx	v	elect	1	f	vulgar	c262cecb01b7f0c39af14c8861e195f997f0f70c
1787	1	ndelt	ⁿdelt	v	harm; impair	2	f	vulgar	90de8e124f37977a236f084af4a73b7bd9f1d11b
1788	1	ndembo	ˈⁿdeᵐbo	n	diaper	1	f	vulgar	1bc2169f3963df82f2117480e48be6bd192188c5
1789	1	ndeng	ⁿdeᵑg	n	accent (of language)	1	f	vulgar	a68ab3a46b86470a043b946df469a1e745ec5dcd
1790	1	ndenw	ⁿdenw	n	partner	1	f	vulgar	56e8516ce26e302d429b36059160d81a897632e2
1791	1	ndeokna	ⁿdeˈokna	n	web	1	f	vulgar	af0f43f5c4447b1ed1866bb1036314f4da76eaa3
1792	1	ndets	ⁿdeʦ	v	would	1	f	vulgar	de9d77811d33345bdf124ca4809f616c389c8306
1793	1	ndewch	ⁿdewʧ	n	charity	1	f	vulgar	cb5df0c03c03709d5d87f684b48746f67dc7f35e
1794	1	ndewe	ˈⁿdewe	n	guest; patron	2	f	vulgar	f751c6f18a3d050a4adc7431a6f14d2c57d34b5e
1795	1	ndews	ⁿdews	v	trick; deceive; bluff	3	f	vulgar	1ab68c5bf93c9cc7a904f23b3af2c0045340d8e4
1796	1	ndewts	ⁿdewʦ	n	uniform; costume	2	f	vulgar	27e678eebcb01de07c8c53b553b6514eb125d38c
1797	1	ndi	ⁿdi	n	thing; stuff; matter (substance; material); object; item	5	f	vulgar	901f8804a8c92740a235d14e17a6fa0600409881
1798	1	ndi	ⁿdi	det	his	1	f	vulgar	5a48bd3d3db3899db7dd93aab99f64e85f203fa6
1799	1	ndib	ⁿdib	v	live; survive; withstand	3	f	vulgar	073cdbeacba512b46f248015994f6a3fd848a2b9
1800	1	ndibik	ˈⁿdibik	n	life (living organism)	1	t	vulgar	aacf822d55a2a18e4b75033fe88d280bd31f960d
1801	1	ndibik lots	ˈⁿdibik loʦ	n	wildlife	1	t	vulgar	e2585dcedc3fdb85e61aa9761109e5e5c7753435
1802	1	ndiblu	ˈⁿdiblu	n	chance; odds; luck	3	f	vulgar	a3c5b3816f7af451f7d0811e60462db78081305a
1803	1	ndich	ⁿdiʧ	v	roam; prowl	2	f	vulgar	b5fc926757d33160aa3faff07ca7263f1224ba16
1804	1	ndichsa	ˈⁿdiʧsa	v	delay; postpone; stall	3	f	vulgar	5f7b76471f2e5c03acd8e338596d4efcffab68ee
1805	1	ndid	ⁿdid	n	rabbit	1	f	vulgar	0c542ed8624063ebfe61565d2b1435838c90ec3d
1806	1	ndidn	ⁿdidn	n	beer	1	f	vulgar	17182e54ce6223c0aaedd14dcceb342b3864e8db
1807	1	ndig	ⁿdig	v	replace	1	f	vulgar	5d3ea1955ae1b0d4f3ce25722e5e9fb1d7dc620e
1808	1	ndigdo	ˈⁿdigdo	v	value	1	f	vulgar	8a0bc0f07c67ad85c4cb815fe0ab327f253c9fa3
1809	1	ndihki	ˈⁿdihki	v	animate	1	f	vulgar	00f754db380cebae9a90c68ad8c8f3db8dd96d92
1810	1	ndihwe	ˈⁿdihwe	n	greed	1	f	vulgar	64f0a70ed2e66ebbf6dd8725361db6eb956be02b
1811	1	ndik	ⁿdik	adv	today; now	2	f	vulgar	29003c7503bcb5e2c18413433ab81fb2ffadfd17
1812	1	ndik	ⁿdik	pron	me	1	f	vulgar	e25748dfccdaa34048ceaae16cf34f319f4b70f4
1813	1	ndikhu	ˈⁿdixu	adj	red	1	f	vulgar	910d67baa39ce7ac8e7f2dff46a5646d3fd87ce3
1814	1	ndiko	ˈⁿdiko	n	patriot	1	f	vulgar	53070a63ba03857395f62cc1075968b329a0a532
1815	1	ndilb	ⁿdilb	n	trap	1	f	vulgar	e207e36d1cbedd190397b9a2b9e685148c0d8cba
1816	1	ndilch	ⁿdilʧ	v	regard; deem	2	f	vulgar	9a551d8f4137a251b345d2859de639059667f567
1817	1	ndili	ˈⁿdili	n	crystal; prism	2	f	vulgar	ba0e85297675a7212cd251173a985d0022ffb8a7
1818	1	ndilp	ⁿdilp	adj	permanent	1	f	vulgar	bf1af4b8096eb2568c00f829d67bd46bdfa84faa
1819	1	ndils	ⁿdils	adj	dry; crisp	2	f	vulgar	026cf9d6b09e8d5e5400253e5dce15a4cc50546d
1820	1	ndilts	ⁿdilʦ	n	box; crate	2	f	vulgar	3caea1c828467d9a13f1a53d0152995992c6b57c
1821	1	ndiltsedya	ⁿdilˈʦedja	n	trunk (large box)	1	t	vulgar	3862f063b5aac1639a7db4a5429c5b389878e79a
1822	1	ndimb	ⁿdiᵐb	n	steel; iron	2	f	vulgar	81b5dd7b9d976cf49184ebf2bd969f8fdb6ad98d
1823	1	ndinde	ˈⁿdinde	v	contaminate	1	f	vulgar	f5fbf0bf395c6b82ff0ee51e82b9f977aa9ff305
1824	1	nding	ⁿdiᵑg	v	donate	1	f	vulgar	fa8fe0b54f3965e1db9ac21211a93710f0219b58
1825	1	ndins	ⁿdins	adv	never	1	f	vulgar	c36c158d245156600c02a018a800233ab71b3d22
1826	1	ndipno	ˈⁿdipno	v	strip	1	f	vulgar	fea041534c3103a50a09558f35ab85e5528c3612
1827	1	ndis	ⁿdis	n	art	1	f	vulgar	46da47013e65bd139da506a8a0368f7adaf9867a
1828	1	ndisedyaws	ⁿdiˈsedjaws	n	weather; climate	2	f	vulgar	f4996ac3a8a523c3d5fa4cf5da7cef81379418ca
1829	1	ndisi	ˈⁿdisi	v	pray	1	f	vulgar	226f7c0091b702246692dea1b1236d2816aa75b8
1830	1	ndisk	ⁿdisk	n	milk	1	f	vulgar	54a0a4e4a1ff9d80a730e1b1f39479a93aae5ddb
1831	1	ndisulch	ˈⁿdisulʧ	n	artist	1	t	vulgar	8b57f6e6d9e85ab66d9b8948446f60c0cd17cb64
1832	1	ndita	ˈⁿdita	v	beg	1	f	vulgar	99e0cf65136e6e369a9ce2cd9d798c62e95f4ef3
1833	1	nditcha	ˈⁿditʧa	n	blade	1	f	vulgar	fba38470cb4bdc17761c8be73723eedcb3bf102c
1834	1	nditcha yokhsipto	ˈⁿditʧa joxˈsipto	n	razor	1	t	vulgar	2135191e635d4fb9856d754c6a64b4e5903615ec
1835	1	nditn	ⁿditn	adj	favorite; popular; famous	3	f	vulgar	d283322355e18e715c80e01223bd4a190053b28a
1836	1	nditokh	ˈⁿditox	v	obsess	1	f	vulgar	97309314b65fe08b23795658a3aeaeb1b10d2ecd
1837	1	ndiwch	ⁿdiwʧ	v	check; confirm	2	f	vulgar	4eb1f3fb635fb90d84258cacbd49828502cf75e5
1838	1	ndiws	ⁿdiws	v	restrict; confine	2	f	vulgar	54aac75535101c761814ec8fe1d6b696af58947c
1839	1	ndo	ⁿdo	adv	as	1	f	vulgar	4fa0f1824b03c9dc1d3c1643f9c96c282be935f0
1840	1	ndoche	ˈⁿdoʧe	adv	nowhere	1	f	vulgar	297f167efdc323b4ffb925f1cd2126521bc0acd1
1841	1	ndochnusk	ˈⁿdoʧnusk	adj	famous	1	f	vulgar	db2b5ffc2b2df3462e1cdb0379b6faf2c85758ba
1842	1	ndoe	ˈⁿdoe	n	kidney	1	f	vulgar	49f73c4340404471485a0b6d7e7858695adf531d
1843	1	ndogch	ⁿdogʧ	v	exploit	1	f	vulgar	3ea85f191b245295de6b981075d746dcbea0a030
1844	1	ndogda	ˈⁿdogda	v	fit; apply	2	f	vulgar	cb794aa80f1c0687e1fc0f7b0c619e355550292a
1845	1	ndok	ⁿdok	n	tower	1	f	vulgar	691e16e95a2375d72689eea2d382af88c835ab8f
1846	1	ndokest	ˈⁿdokest	n	olive	1	f	vulgar	90c4fa64f6f3b137410b476cee661faa7610e816
1847	1	ndokh	ⁿdox	n	officer	1	f	vulgar	faf4b53636d08ed27ab2f4f6d62350a3ef5ebdc5
1848	1	ndol	ⁿdol	n	boyfriend; girlfriend	2	f	vulgar	f615b24c9c75a95e6edbadf9d005c70054c76665
1849	1	ndoll	ⁿdoll	prep	for (a period of time or length of distance)	1	f	vulgar	884cebdb3fd0cf104ec209586218c40198bd2dee
1850	1	ndols	ⁿdols	v	become (begin to be); become (change into)	2	f	vulgar	5e56ad1a7175038c189677982a4d32e1c11a5bc3
1851	1	ndolt	ⁿdolt	adj	light (weight)	1	f	vulgar	248954503660e29b53a79bf269d3d44d5586b773
1852	1	ndomb	ⁿdoᵐb	n	hospital; ward	2	f	vulgar	315e6b5474ca4cf6347d262ca4a46b69d749d3b8
1853	1	ndonda	ˈⁿdoⁿda	v	lose	1	f	vulgar	364004487e49f4b0f542fcf46371fe0740244e17
1854	1	ndonde	ˈⁿdonde	n	piano	1	f	vulgar	ee65e2b6b1776d4711f66d6345654157c623b06e
1855	1	ndong	ⁿdoᵑg	v	interpret; translate	2	f	vulgar	6fd401e97446465f8d75cc41851c6128fb545e92
1856	1	ndonkh	ⁿdonx	prep	through	1	f	vulgar	1239cdc60edc4729fe50c031f18ea1363acd6008
1857	1	ndons	ⁿdons	v	inhale	1	f	vulgar	9bf3e20e6d2f60ef071112a3f3ec4933fef77f6e
1858	1	ndonw	ⁿdonw	n	fringe; mane	2	f	vulgar	2a3a8e7adaaa4f3733c14fa6c2c9ad8fda664d3b
1859	1	ndos	ⁿdos	n	sugar	1	f	vulgar	da9a9fbe0e32a37daa1e4bb62d3250276baae7a4
1860	1	ndosa	ˈⁿdosa	v	radiate	1	f	vulgar	20fc6e5f538a4b5507f5ab22452be39a344b8aa5
1861	1	ndosk	ⁿdosk	n	coat; jacket; layer; cloak	4	f	vulgar	eece229d94b99fb9e3b1be524a40d67092f8bd82
1862	1	ndost	ⁿdost	prep	out; outside	2	f	vulgar	3822b8041820837a1a30378201296f9389ed0c4c
1863	1	ndotdewpusk	ⁿdotˈdewpusk	v	disguise; deceive	2	f	vulgar	b7cc66db6a243fdaffaaee86e4b6f81f869f6707
1864	1	ndotkanw	ˈⁿdotkanw	n	toddler	1	f	vulgar	25fc645c976246e7a6a092be9555d02244dfb90b
1865	1	ndotn	ⁿdotn	n	demographic	1	f	vulgar	0d08d541ac9f5b3e6b160098b5e333f5503a45fb
1866	1	ndots	ⁿdoʦ	n	lung	1	f	vulgar	ba48295932ddc81cb284c55f79de94e5d73cc64c
1867	1	ndotsne	ˈⁿdoʦne	adj	aesthetic	1	f	vulgar	4923bd69479f3026ec1be24a1f018ea7726a0c74
1868	1	ndows	ⁿdows	v	chop	1	f	vulgar	7e9bd1c1bf3064a737109582e4f8789f733e448d
1869	1	ndoyna	ˈⁿdojna	adj	warm	1	f	vulgar	af3d28f3d278b3afdeffcb01dc7f363b5294ee2d
1870	1	ndoytalkh	ˈⁿdojtalx	n	feather	1	f	vulgar	4de12d223f64c3ba494091bf603a69c60018597a
1871	1	ndu	ⁿdu	n	state (condition); condition (state)	2	f	vulgar	2f4862408df4db3fbb0e9d04b9c1c1992a331d1e
1872	1	ndualt	ˈⁿdualt	adj	great (very large); enormous	2	f	vulgar	f89a932052e9c0b642cc054262c3fb85d608b9b0
1873	1	ndub	ⁿdub	v	disturb; disrupt	2	f	vulgar	2c9b2756307afb53462b48cb6a052c620bb0124e
1874	1	ndubn	ⁿdubn	v	bump	1	f	vulgar	a0ea43a8f0d08c026f2ee51b78e19f6a68705ba7
1875	1	nduch	ⁿduʧ	v	flash	1	f	vulgar	ff40c1323657eb5334f3b53455fe46a68cf5524b
1876	1	ndud	ⁿdud	n	tap (faucet)	1	f	vulgar	5e5665f5f5edd2072c2167655a2cd1239444220b
1877	1	ndudn	ⁿdudn	n	pole; mast	2	f	vulgar	6060e9853126e53efe4a394213bfd954b56d2577
1878	1	ndug	ⁿdug	v	trust	1	f	vulgar	2fcc7c69922cbe8b81cf45f6c6a3726bacdf61b0
1879	1	ndugo	ˈⁿdugo	adj	backward	1	f	vulgar	88ef6fcb7e73a09d2307481e11476bc3d19514ed
1880	1	nduk	ⁿduk	v	attach; stick	2	f	vulgar	515e4ddfa6fa5cb7263b4228bdd2847ef9431e18
1881	1	ndukho	ˈⁿdukho	adj	blind	1	f	vulgar	4e2f21ec0d227a1df53a2a8667b4efe68d781741
1882	1	ndul	ⁿdul	n	drain	1	f	vulgar	e823debce3f1e62af069fce10ea3fc447de74d55
1883	1	ndult	ⁿdult	n	frenzy	1	f	vulgar	4759a3a84925279f82806ab0552f86efbc97ebe2
1884	1	ndunkh	ⁿdunx	prep	around	1	f	vulgar	92ed9bdf3f62ba16c897380cab347580d31d3ce7
1885	1	nduo	ˈⁿduo	n	half	1	f	vulgar	422c6a5a41007e4bd30915b43dd002ee607d1504
1886	1	ndust	ⁿdust	n	linen	1	f	vulgar	4a228f96177838082649dd3afc720e132a6ff220
1887	1	nduswolkh	ˈⁿduswolx	adj	busy	1	f	vulgar	957411135fe7f6ba0989de67d9c1d1ce09666813
1888	1	ndutbo	ˈⁿdutbo	v	compose	1	f	vulgar	df3de9e824e106d453a88bae4dc60a8b5c635512
1889	1	ndutgu	ˈⁿdutgu	n	pot	1	f	vulgar	7cb4e10ffe28ee014f6cc3df5ea5c5ed33f9ee06
1890	1	ndutgudya	ⁿdutˈgudja	n	cauldron	1	t	vulgar	663dadc065e7589e4f645adde383f84b7515a5a3
1891	1	ndutn	ⁿdutn	pron	anything	1	f	vulgar	30f155cd1fd37f59e327be8abc8eae2bd1bbf04c
1892	1	ndutnilts	ˈⁿdutnilʦ	det	whose	1	f	vulgar	d7cbd2aa93d62b60ea0f050edaab16e79ac7ef86
1893	1	ne	ne	n	child (young human being); child (son or daughter of any age)	2	f	vulgar	3f2bea0752f68dd8a7c83453b2dae2caaea7c0c9
1894	1	neats	ˈneaʦ	n	desk	1	f	vulgar	877258fbdf03841fcc7a8af382b5f0ef10b595b3
1895	1	nech	neʧ	n	verse	1	f	vulgar	f8fb36c3a572d686953b93a1dec0f133ae545d2b
1896	1	ned	ned	n	finger; claw; hook	3	f	vulgar	4c43ca6eb51870dd5558508a17fee6785f6d92ec
1897	1	ned ibli	ned ˈibli	n	toe	1	t	vulgar	ae444cdb74d6bd4f1185e7bcf205ebbe3d1d70f4
1898	1	nedyo	ˈnedjo	n	clinic	1	f	vulgar	2dfacab712af28d23bae39f46a723e15258f717c
1899	1	negch	negʧ	v	suck; extract; pluck	3	f	vulgar	d0e0c23608a7d00d52fd4a2b6e42a6f1438be3e5
1900	1	nei	ˈnei	n	ginger	1	f	vulgar	2254205a19705f91636435659a02a79b1c54dbe5
1901	1	nek	nek	n	crest	1	f	vulgar	bc686cd579d8806e064e23b1c5730e366a7bd4d8
1902	1	nekhi	ˈnexi	v	turn; rotate; wind	3	f	vulgar	7cbabd2f890fab265d4832e704f62e53fe028732
1903	1	nekno	ˈnekno	adv	later	1	f	vulgar	549053a59b998df1e1ee80e648082483cb1fd3ce
1904	1	neksutche	nekˈsutʧe	n	descendant; heir	2	f	vulgar	74956743e1dd09cb72ee6c6c828d2c43efb3f205
1905	1	nel	nel	v	work (function)	1	f	vulgar	354edd9b22207b988cc6e3a54c8e25602f345cf9
1906	1	nelb	nelb	v	decorate	1	f	vulgar	1b3e5eea21f8adb3ce98f1ffede402fa32193708
1907	1	neld	neld	v	afford	1	f	vulgar	23ad2932d9e93a0e8b772640845fab68c1067e64
1908	1	nell	nell	n	bully	1	f	vulgar	56f5360ebc042a8522fc0b2f4accb17872d24b9d
1909	1	nelp	nelp	n	friend; acquaintance	2	f	vulgar	b66603abae76221b2037508ff6dd7fd6ce2392e5
1910	1	nels	nels	n	calf	1	f	vulgar	65782feba4e9bf26ab090ff6021af9846746f2a3
1911	1	neng	neᵑg	adj	benign; gentle	2	f	vulgar	f8ee2b7959d7ffec62717d97601f58448126fb1a
1912	1	nennas	ˈnennas	v	indicate; express	2	f	vulgar	6b4115fa99093ecde3ee747c4de113dbeec617c3
1913	1	nens	nens	n	shape; architecture	2	f	vulgar	0aa625b122d3f00493b4b4e47e281577c0ad2a79
1914	1	nes	nes	num	third	1	f	vulgar	f633fe5014a6fc088cef932dee71bcd5c70ea962
1915	1	nesk	nesk	adj	accurate; valid	2	f	vulgar	3993ca2dcec04d860915b1e09b592fb21e2681de
1916	1	nesso	ˈnesso	n	fly	1	f	vulgar	2d65aba8076d2d27969107e270de97cfc1623868
1917	1	nest	nest	n	flu	1	f	vulgar	ee73e2f1c50e6f15fdd14645382736cc11b49731
1918	1	netn	netn	v	escort	1	f	vulgar	dd2cc5f3ed265cac341fa42d6d94a061ee9968a3
1919	1	newpab	ˈnewpab	n	birth	1	f	vulgar	781d8ad4c81a77503d2d274c255d3700d089e1e3
1920	1	neyl	nejl	n	range; extent	2	f	vulgar	778491c98fe7eb09824ca1cdc22c940cf9c7b140
1921	1	nga	ᵑga	adv	still	1	f	vulgar	1b205a9efd6cf0b1d490a406db0c6e6f3acd5918
1922	1	ngach	ᵑgaʧ	n	medal; badge; symbol	3	f	vulgar	a81bb8cfc1bfce4ba6796721649f4516a378986a
1923	1	ngad	ᵑgad	n	war	1	f	vulgar	bec206cd36c1dfeeb49750a0ff7c90dd894d84bf
1924	1	ngad onkh	ᵑgad onx	n	crusade	1	t	vulgar	b489a4119371daddc7c5f39bd85553ead45c8798
1925	1	ngadn	ᵑgadn	v	worry	1	f	vulgar	4bef7ca123732882fc2af572f59acaba3855bc18
1926	1	ngadulch	ˈᵑgadulʧ	n	warrior	1	t	vulgar	69398e8b2d7862f8a259eda2bce39c76a6807f96
1927	1	ngadyo	ˈᵑgadjo	adj	delicious	1	f	vulgar	af5064099af847169bfa33651c9824c1a2bfaece
1928	1	ngag	ᵑgag	v	arrest	1	f	vulgar	50313b630fa2dda8d6dd2ecf80d4bb5df6b80436
1929	1	ngagch	ᵑgagʧ	adj	bald	1	f	vulgar	719fb39e220402bef22c223a6715fb05a796a713
1930	1	ngagech	ˈᵑgageʧ	adj	usual	1	f	vulgar	94d325ae12a9b85ac91e41154b035b836601e972
1931	1	ngagechisk	ᵑgaˈgeʧisk	adv	usually	1	t	vulgar	19493f22317ced7bf989c111288f88551e78f1aa
1932	1	ngahki	ˈᵑgahki	n	bread	1	f	vulgar	700f269952cd46b41e6d6837b00fb028339bebbc
1933	1	ngahki tsach	ˈᵑgahki ʦaʧ	n	cake	1	t	vulgar	ab493f6f9a7a68d939c051c11020bf28511ba0a0
1934	1	ngaho	ˈᵑgaho	adj	vicious; cruel; wild	3	f	vulgar	66263067295191289c80c4a9e04a31270ad3295f
1935	1	ngahomb	ˈᵑgahoᵐb	n	bed; mattress	2	f	vulgar	235882e136a57c493d15c8e3fad9679de8f9852f
1936	1	ngak	ᵑgak	v	belong	1	f	vulgar	de97e28ebae934d96af99fee7fb8ae79727cde3f
1937	1	ngaka	ˈᵑgaka	n	policy	1	f	vulgar	946e3f170e54430c67fb1ea2b189e38a2d40b876
1938	1	ngaketya	ᵑgaˈketja	n	match (for fire)	1	f	vulgar	2499b492484f7c14870236f2d42aa4c0c59c645b
1939	1	ngakhe	ˈᵑgakhe	v	supplement	1	f	vulgar	a7a47907a8e9509d59f84c02c0ef08cd41e195c7
1940	1	ngakhedn	ˈᵑgaxedn	n	tide	1	f	vulgar	a9e365e8b626ed0c7a3d735205979a9e5b394791
1941	1	ngakhga	ˈᵑgaxga	n	eclipse	1	f	vulgar	78bec60630d95415fd632f177883f0055660b164
1942	1	ngal	ᵑgal	n	percent	1	f	vulgar	cded9517acd2cfc25f11a80c47ad8018eae1c0a7
1943	1	ngald	ᵑgald	n	broom	1	f	vulgar	6a80ddcefe10fdf0f0b681323f89593badf88f50
1944	1	ngalkh	ᵑgalx	n	spine	1	f	vulgar	ccbe529fef96febcc7995649e64781d49f9209bc
1945	1	ngalp	ᵑgalp	n	mound	1	f	vulgar	8ff6b0bd55d73118ea0fd20f25d0b8b4aceccf7f
1946	1	ngalts	ᵑgalʦ	n	university; academy	2	f	vulgar	9129579b47ed5952b7a722a22bbf20c424af3b13
1947	1	ngask	ᵑgask	v	wear; put on	2	f	vulgar	b57be182042b13aa5917ce8f259f576257eef36e
1948	1	ngati	ˈᵑgati	v	guess; estimate	2	f	vulgar	3260b8714a2aa39d75d24a1bb27f7f0b14d8c764
1949	1	ngati	ˈᵑgati	n	guess	1	t	vulgar	4258ee4881e7faeb5a2d3aaab5e162da58925425
1950	1	ngatn	ᵑgatn	n	dream	1	f	vulgar	b7d097260416247968a1508f20d09f3d0792da2e
1951	1	ngatn	ᵑgatn	v	dream	1	t	vulgar	8fa9ba9936d7891e6bc0c2f4ec4b90b020f96d7b
1952	1	ngats	ᵑgaʦ	n	cat	1	f	vulgar	81d18113b82a4a53f3f39f78131157b9f833b4fc
1953	1	ngayk	ᵑgajk	n	tablet; slab; loaf	3	f	vulgar	9d8e4f8ba4f9a2f627df3782440d706d6e93563a
1954	1	nge	ᵑge	adj	sick; ill; unwell	3	f	vulgar	65024662918607b1aa5d42de53b0fbf384005c95
1955	1	ngeb	ᵑgeb	n	fence; barrier	2	f	vulgar	abba13b271b725c33fbb05b553b516fad7f2ef49
1956	1	ngebn	ᵑgebn	n	town; city	2	f	vulgar	f54bea2c1fd789215571c9dd182f5048dff765b2
1957	1	ngebn yo	ᵑgebn jo	n	village	1	t	vulgar	0ceb44b5dc28019c44c1803b5be3cd9ea4ebc7da
1958	1	ngebn yo yoba	ᵑgebn jo ˈjoba	n	resort	1	t	vulgar	d5d4ee091505f245e94e47ecc6e21161396160ee
1959	1	nged	ᵑged	v	defeat; beat	2	f	vulgar	b9becd9504453477509bb5ceaaf020d5475074e8
1960	1	ngede	ˈᵑgede	n	pair	1	f	vulgar	d9a46098003f44b9c21a0fce0e12944921390184
1961	1	ngedn	ᵑgedn	n	island	1	f	vulgar	6fa82649c1db801e267df1e7b7fa749da1c96931
1962	1	ngedn nduo	ᵑgedn ˈⁿduo	n	peninsula	1	t	vulgar	9286b96955112982874754f3e75b964ad968b7cd
1963	1	ngekh	ᵑgex	n	port	1	f	vulgar	0ffae67d8879c26bfb347a010d5dc130a83fcc93
1964	1	ngelch	ᵑgelʧ	n	fabric; textile	2	f	vulgar	2182d1caa89480158b50d6a5fa8d2f76b28627ef
1965	1	ngell	ᵑgell	v	wind	1	f	vulgar	1fdaf59d60010efafaa0516ffcf994fe97f9616b
1966	1	ngelp	ᵑgelp	n	reef	1	f	vulgar	e846934ec9e270ab1a51af4cbe2cd4d3a9cd0591
1967	1	ngend	ᵑgeⁿd	n	tattoo	1	f	vulgar	eef7fc358a43b2b917ba6d22649fb454ff34855e
1968	1	ngene	ˈᵑgene	adj	different; various; unique	3	f	vulgar	40fd4a523d9f96f8a42123bb5bd5eeb3e1e1c455
1969	1	ngeng	ᵑgeᵑg	n	joke	1	f	vulgar	0bec44b451919252616bb0ff7ef1197f97a7f7a9
1970	1	ngenkh	ᵑgenx	n	cousin	1	f	vulgar	4eeb7190f66e4c7f4c583758b99f61be55f47ca0
1971	1	ngepid	ˈᵑgepid	n	giant	1	f	vulgar	e4150023da6119bd25b1a5bbe3713679ed342419
1972	1	ngepkha	ˈᵑgepxa	n	garden	1	f	vulgar	35ee419c5ab7802eb29f7def1f9786a3d04b9d57
1973	1	ngepkhalch	ˈᵑgepxalʧ	n	gardener	1	t	vulgar	6faf3a952e68f8cd0091088a52dd5738ee1ef0dd
1974	1	nges	ᵑges	n	sequence; order	2	f	vulgar	4959a3d50a23ce56767a58f430ce41757b1e7d7b
1975	1	ngesots	ˈᵑgesoʦ	v	order	1	t	vulgar	a85503129a1751330bdbc28ad57082d426169a03
1976	1	ngeti	ˈᵑgeti	n	demon	1	f	vulgar	4d4429e3fce40b48e1c58ff7e7b606d49771b2a1
1977	1	ngetkha	ˈᵑgetxa	v	choke	1	f	vulgar	81b09f257da3e52468929c7c8c6a4b3acf446233
1978	1	ngewch	ᵑgewʧ	v	touch; feel (sense by touch)	2	f	vulgar	abe8a15d2ba9219fadaa4864eaee4617d91d6617
1979	1	ngewe	ˈᵑgewe	v	found; establish	2	f	vulgar	0ae346077fbbe7a18a0624e2cf41666e9363179a
1980	1	ngi	ᵑgi	v	help; assist; amend; improve; relieve	5	f	vulgar	55a8a51a4f3612eacc9e44c0ad10296a70c99887
1981	1	ngi	ᵑgi	n	help	1	t	vulgar	1008dcdd0ecdaddec67b06110bc6837430311ef2
1982	1	ngibn	ᵑgibn	n	trail	1	f	vulgar	a88817c0262fd35a4b8dd50f26b2291e3f046ddf
1983	1	ngich	ᵑgiʧ	n	lust	1	f	vulgar	72bb515be2153ecc5b0bda2f9e11dc90dcef2475
1984	1	ngid	ᵑgid	n	rebel; guerrilla	2	f	vulgar	d1e1a2bc40388186aee37babfba9be377e76090a
1985	1	ngidn	ᵑgidn	adj	angry; mad	2	f	vulgar	bb1e3a3fe02eb3579ec6083b65772b1dff524a45
1986	1	ngidyo	ˈᵑgidjo	n	magic	1	f	vulgar	55b15bb2ac167de5a81914ec9179e5a228a6ae90
1987	1	ngik	ᵑgik	n	goal (objective); target	2	f	vulgar	bf5934c13f4daae55b6b9a84b125497365bbe648
1988	1	ngikhko	ˈᵑgixko	v	attract; lure	2	f	vulgar	74c244c0ca1460ec62688d9ef9d3b0b725b1504c
1989	1	ngikhkoi	ᵑgixˈkoi	adj	attractive	1	t	vulgar	45ff7ff11ee8940b8e2c50b13dce088f12c850d2
1990	1	ngiksi	ˈᵑgiksi	n	click	1	f	vulgar	6ead07457f11a4a17d7c3389cf0cf079dc3e74a9
1991	1	ngiku	ˈᵑgiku	n	erection	1	f	vulgar	b80a3051df14b794ad6807f937502899922fa018
1992	1	ngil	ᵑgil	n	dungeon	1	f	vulgar	92d36fdc6b4bae4d027f87cbbb0bbe8af8c7eeef
1993	1	ngilkh	ᵑgilx	v	dig; scoop	2	f	vulgar	1f245d892bc796b65b92486845ddfb7f4885c9ee
1994	1	ngill	ᵑgill	n	fungus	1	f	vulgar	266c425f694e45bb6564c623a2db8f6b04f81a1a
1995	1	ngilp	ᵑgilp	n	urine	1	f	vulgar	25ee60eb8ebbf4c8403bb255f7673383aaa92940
1996	1	ngils	ᵑgils	n	life (lifetime); life (soul)	2	f	vulgar	6d99ed179b07ebd3b7e6a6ad7bc7142c8bb96082
1997	1	ngilt	ᵑgilt	n	culture; tradition; ritual	3	f	vulgar	406928dbf01c1fb33481190c7e9278923ef943a9
1998	1	ngilts	ᵑgilʦ	n	premiere	1	f	vulgar	4ed145c0cf0c7d1832e51aab17cca6eb51537b18
1999	1	ngiltuyt	ˈᵑgiltujt	adj	cultural	1	t	vulgar	eede3cd9e44422f417acbd952167e03f19b41f85
2000	1	ngilu	ˈᵑgilu	n	picture	1	f	vulgar	e181fedc100d549accb42126f844437a9399252f
2001	1	ngimb	ᵑgiᵐb	v	reproduce	1	f	vulgar	a05c0d1ab85edf2012979285c0869512ff31fef2
2002	1	ngimbi	ˈᵑgiᵐbi	v	cram; jam; squeeze	3	f	vulgar	b76a0222810ab6b41d95dd621ddc21d463573571
2003	1	ngind	ᵑgiⁿd	n	system	1	f	vulgar	d5567352028442bf611b85e7c8eda9fde2b0d177
2004	1	nginw	ᵑginw	n	tribe	1	f	vulgar	54c259e7fb5e24d2281b7e8b621469fea9a5c086
2005	1	ngis	ᵑgis	v	return; go back	2	f	vulgar	9b72f577b05d93312268b48e3596fd337eef42ca
2006	1	ngisk	ᵑgisk	n	story; fable; plot; fiction; narrative; novel	6	f	vulgar	73fe36e9321f0ec03ad09bae8e8ca8a79ef2f2e4
2007	1	ngisk chul	ᵑgisk ʧul	n	history	1	t	vulgar	71fefdce0ca1e450472cca2f0b25632239b7c6cc
2008	1	ngist	ᵑgist	adj	rugged	1	f	vulgar	8896f9526fa8a83da9c380bc310133344c98115b
2009	1	ngitn	ᵑgitn	v	surround	1	f	vulgar	333d07cb3de14f0701f32123956879a5c2b8b159
2010	1	ngits	ᵑgiʦ	v	drench; flush	2	f	vulgar	4a504a6a0ff5e68dbd3f9a022c5ce0d9862b19c8
2011	1	ngitse	ˈᵑgiʦe	n	stomach; gut	2	f	vulgar	a3208163830632f3e3cbe69c070351c5fb53513c
2012	1	ngiws	ᵑgiws	v	paralyze	1	f	vulgar	77ee03f074dee7cb848efe3cfa48808fe2d9edc0
2013	1	ngiwsa	ˈᵑgiwsa	v	regret	1	f	vulgar	2aaf2e42d3c6005aaf9569818cc7a240a1042dfb
2014	1	ngiwsels	ˈᵑgiwsels	v	stretch	1	f	vulgar	1ae3fb536b77bd6713c86f5db5f9a4d9f485f589
2015	1	ngo	ᵑgo	det	both	1	f	vulgar	f02055c078fad99dcf4da40b3c0dc9b585bba21f
2016	1	ngobn	ᵑgobn	n	amount; quantity	2	f	vulgar	faeb93559405791478e6e5143f52a94320075fba
2017	1	ngobu	ˈᵑgobu	n	mass	1	f	vulgar	2c54b5fd2d75c60eb41355e98c72fd1861b2bb4d
2018	1	ngoch	ᵑgoʧ	n	exhibit	1	f	vulgar	1a22c783f902c667438665b416ba8948acdd647b
2019	1	ngod	ᵑgod	n	purpose	1	f	vulgar	7e3b08d3cb87070b7533d605c807bee3bc049e72
2020	1	ngodn	ᵑgodn	n	carrot	1	f	vulgar	017921d80e26588440395c3eb76e15c54cb56767
2021	1	ngog	ᵑgog	v	stick; cling	2	f	vulgar	2f54fff729ea8a47ab1ce3918d4c5d0becaa4a0b
2022	1	ngogi	ˈᵑgogi	adj	sticky	1	t	vulgar	fe1c9767572b04a21417e46511c3ab7490dde2eb
2023	1	ngohi	ˈᵑgohi	v	enjoy; appreciate	2	f	vulgar	f7673f57acf34016e9884690d2ff32e4607ab8a7
2024	1	ngok	ᵑgok	adj	ugly; awful; terrible	3	f	vulgar	27468420e3ea822d036d87fba66a0ef6f315dfad
2025	1	ngokok	ˈᵑgokok	adj	gay; homosexual	2	f	vulgar	dd720874af07f36b233f9809c6eb4acfc00cf4ea
2026	1	ngol	ᵑgol	n	city	1	f	vulgar	e65c82285e33ebdb421429cb2514090afb6a62ec
2027	1	ngolch	ᵑgolʧ	adj	instant	1	f	vulgar	1f7dedd89e6ba4667d08048581a233a75319f6a5
2028	1	ngolt	ᵑgolt	adj	black; blue; purple; green	4	f	vulgar	deff2a3e75ecf9c87b231aac39bc302affc12b45
2029	1	ngolts	ᵑgolʦ	n	juice	1	f	vulgar	fb12f6cc5922f4af66d6c2a889f624150554bf63
2030	1	ngomb	ᵑgoᵐb	n	mug	1	f	vulgar	bcc7e7d661eba0b4d12426a444e175c6cba51e89
2031	1	ngonchi	ˈᵑgonʧi	adj	awesome	1	f	vulgar	13e9b65fa2c8a6c2bdd76cd036b65510a697502a
2032	1	ngonda	ˈᵑgonda	n	brass	1	f	vulgar	caee9a103b810c155ba4fb4cc6478ad3ab9462d0
2033	1	ngong	ᵑgoᵑg	v	own; possess	2	f	vulgar	6210c3a2e65ef8c8da8ddf51c5ea44f7e9bcbc85
2034	1	ngongulch	ˈᵑgoᵑgulʧ	n	owner	1	t	vulgar	31f1d14c56228e615e2a50998ee0fe6e29c17d5f
2035	1	ngono	ˈᵑgono	n	world; sphere	2	f	vulgar	62ad38e7b2e7d05bd23798add04bd02c9cf4fb30
2036	1	ngons	ᵑgons	adj	steep	1	f	vulgar	97b2296ca067d134ee93574e3629eb319641f49a
2037	1	ngonw	ᵑgonw	v	wrap; drape	2	f	vulgar	a6f03ed8412159424272ed394b04af23560e13ac
2038	1	ngos	ᵑgos	v	cry; sob; weep; mourn; lament	5	f	vulgar	bd804da73367669782084dab8f0db4e387d8d1f8
2039	1	ngosk	ᵑgosk	v	defend; protect; resist; withstand; justify	5	f	vulgar	9df8c5f675634ebbd120f530358233c00348d3a5
2040	1	ngosselt	ˈᵑgosselt	n	membrane	1	f	vulgar	7d1f3e3789e097a15ce490b6685d99ba5fc5c410
2041	1	ngotn	ᵑgotn	n	tape	1	f	vulgar	7475529f9fb738e5a6ac481c679fc09be6dc02f7
2042	1	ngoyle	ˈᵑgojle	v	deploy	1	f	vulgar	23d05fabd971d5073152e0692443505c3782f200
2043	1	ngu	ᵑgu	v	miss (not hit); miss (not take advantage of)	2	f	vulgar	43982afe3b0fa703b5e5e529f9b8ebf7bc849ebe
2044	1	ngublo	ˈᵑgublo	adj	stiff	1	f	vulgar	11ed1e61efd5b9efcc5211b541376845d3305344
2045	1	ngug	ᵑgug	n	clause	1	f	vulgar	ec63e078d99916b5a01d7b4ac3c12771ee7cd0c5
2046	1	ngugch	ᵑgugʧ	v	take apart; dismantle	2	f	vulgar	f985891b9658fac610af4d978806eb05b3006b13
2047	1	nguk	ᵑguk	n	bathroom	1	f	vulgar	1b2734068357ab6ef69d59f4f3b5be9ec9d4e641
2048	1	ngull	ᵑgull	v	manipulate	1	f	vulgar	d822b027b53625652dbba4867cd8b5c1f7294a62
2049	1	ngullo	ˈᵑgullo	n	disease; defect	2	f	vulgar	f2819e55144ea875fc31469eb2dc16c8d602379f
2050	1	ngulp	ᵑgulp	n	oil; grease	2	f	vulgar	d694e394e269fcc1006b4d3918c55713409a7e5b
2051	1	ngult	ᵑgult	n	code	1	f	vulgar	fa765f1a28ab2b62b1e8981c90d99d641cabc20c
2052	1	ngults	ᵑgulʦ	v	long (want for)	1	f	vulgar	83a8f9fe27f17eefcaea63a1dd69267bb7f61a2e
2053	1	ngung	ᵑguᵑg	v	shout; yell; call (cry out)	3	f	vulgar	d51b8543d8ba11c0756dc8da84ba8f00685b7c9b
2054	1	ngunga	ˈᵑguᵑga	n	crust; bark (of tree)	2	f	vulgar	af002eb389a275ee845c579ed95c4c546578748c
2055	1	ngunkh	ᵑgunx	n	fan (enthusiast)	1	f	vulgar	dfd65fbead39d8d54ca76eb7ce0f66a439e553dc
2056	1	ngus	ᵑgus	n	butt	1	f	vulgar	67bb7141bba7d7e0a9ea769b4c83b9c88f9e6851
2057	1	ngutgo	ˈᵑgutgo	adj	soft; smooth; gentle	3	f	vulgar	a0277ab476c364462c32ee68647e35bd50e60ac4
2058	1	ngutn	ᵑgutn	adj	damn	1	f	vulgar	f29587d7e9383625740ca8b8ff7c9ee9315cb94c
2059	1	nguyu	ˈᵑguju	n	snack	1	f	vulgar	d0222a2bbc6b4a8fd2f40efbf8f2f95de6ae4d98
2060	1	ni	ni	v	put (place); put on	2	f	vulgar	9b670df66e292171b11c5e2cc0129257ca7d28f5
2061	1	ni	ni	pron	we	1	f	vulgar	6162f353d4428fb909338879d32bb87fe07bde04
2062	1	nib	nib	n	herd; flock	2	f	vulgar	fd8e3473606bafa490a1954bf5ce7f510ea40ab1
2063	1	niblib	ˈniblib	n	source; origin; well; resource	4	f	vulgar	dda9939b22cd3b5fef5f7cc4702545a7ffc03430
2064	1	niblins	ˈniblins	v	erupt	1	f	vulgar	92d8755e01c1cfa71cece10c9f1d54819c4e4f83
2065	1	niblo	ˈniblo	v	quit; give up	2	f	vulgar	6db2e4ac3c760e3b6e19f08d1fdcb2affed9f9d2
2066	1	nid	nid	v	carry out; implement	2	f	vulgar	a6f720fc8b7488619725821c5a6656973047581e
2067	1	nide	ˈnide	n	organism	1	f	vulgar	8644db87bdd46caff188d9cc3f5f1126b7667415
2068	1	nidn	nidn	n	vinegar	1	f	vulgar	fc01cb7bc2e8e1f57ee6be4a2a9f3e0dbb23a033
2069	1	nig	nig	n	kid	1	f	vulgar	d67fcf32a58de8c538965a059b8a578eeb10b901
2070	1	nigch	nigʧ	adj	parallel	1	f	vulgar	ada7dd3cb34dc4640c411fbe89ac1d43d4572b9b
2071	1	nigdeblak	nigˈdeblak	n	villain	1	f	vulgar	48ffedf13e20c40ca309840c4b9706165f0492a0
2072	1	nihe	ˈnihe	v	tie	1	f	vulgar	faebd6688350da7db3ac31797250bf6a5220cf7c
2073	1	nik	nik	num	six	1	f	vulgar	5605ceea0c6d815845fcf18fcb473f92a7376923
2074	1	nikh	nix	num	first	1	f	vulgar	aed5be5f7ad83b03fc01f2796cf0bb67bcad1762
2075	1	nikhidya	niˈxidja	v	announce; proclaim	2	f	vulgar	5088c8189631f15e11288bf8fb8682d322a37a98
2076	1	nikolch	ˈnikolʧ	n	celebrity	1	f	vulgar	2da41e0767234cf4c9675dfffe5dfc64a9168703
2077	1	niksid	ˈniksid	v	sponsor	1	f	vulgar	44a89c4cbbcf2b5f2c26323107a02b4e96b549a1
2078	1	niktsons	ˈnikʦons	n	diary	1	f	vulgar	192dafc657efda2a55092eeec96f2f566a2b398a
2079	1	nil	nil	n	police	1	f	vulgar	a7a200fab40b9b6ddf22c5932cdf5c327e3fe0c1
2080	1	nilb	nilb	n	option	1	f	vulgar	70869260bcb07e5d2616e6a3c6c10dc97bd7978d
2081	1	nilbo	ˈnilbo	n	electricity	1	f	vulgar	0bd357b78af67c2ab290ebda67bbb1c0fed89b52
2082	1	nild	nild	v	blow	1	f	vulgar	9840f355efc9a54de364a3432531d8ba31338429
2083	1	nilkh	nilx	n	museum	1	f	vulgar	9dc86337ddc3eb26659351d4c7a11d100c7c58eb
2084	1	nilp	nilp	n	sample	1	f	vulgar	715116292c8ed9ef57d9b76bf63fa224e3a754ee
2085	1	nilts	nilʦ	adj	awkward	1	f	vulgar	5462d2b9e2bc1af2623b5847e9dc1fe414246b19
2086	1	nimb	niᵐb	n	unit	1	f	vulgar	dc9ebd7ebc93e29bad5d3311ff1d7f5e3101add0
2087	1	ninbis	ˈninbis	n	embassy	1	f	vulgar	33c5b5c66300fbbb247a51bfb2e43527ad2fe41d
2088	1	nind	niⁿd	n	time; past	2	f	vulgar	bb567c7db33c4bf4a94264d30da59871cc88c110
2089	1	nind la	niⁿd la	n	future	1	t	vulgar	6d98bba57a0264cf2021891d8d7585ca23452365
2090	1	ning	niᵑg	v	thank; praise; bless; admire	4	f	vulgar	242743b7ba5964318ff29ea2e8bf17b2859305b6
2091	1	ningi	ˈningi	v	install	1	f	vulgar	d5d3a51bc3bf2b7346ccca537b89f77a5728eb20
2092	1	ninhu	ˈninhu	n	catalog	1	f	vulgar	9f924a4abb15a30260cbdc3eb3fc5528805cef07
2093	1	ninpend	ˈninpeⁿd	n	creek	1	f	vulgar	3dd9072524f6a29e30641be7d36bffedfd686adf
2094	1	nins	nins	conj	since	1	f	vulgar	0829122e9ae58859b4b86cd3d96f031e3e309ebd
2095	1	ninyub	ˈninjub	v	crash; collide	2	f	vulgar	1a6a277bcff1ecbb644bc5004d1a6c709a5e3c61
2096	1	nipik	ˈnipik	n	nutrition	1	f	vulgar	5f541327c8d6dbe330ee5c3047fe0425fe2ac48e
2097	1	nipne	ˈnipne	n	drama; story; fable	3	f	vulgar	9912bef68cfbb4799a916a4bba9fece06a37c685
2098	1	nis	nis	adv	sometimes	1	f	vulgar	4d4b712d21fbc437f677659d02a4a70d3214c09d
2099	1	nisk	nisk	n	seat; chair; buttocks; stool (seat)	4	f	vulgar	8e0138909ab563b785c5e39830f8620762e64118
2100	1	nitn	nitn	v	share	1	f	vulgar	914fdbcc49415fc976445e60fb4134835f940b8a
2101	1	nits	niʦ	n	week	1	f	vulgar	7397f190f4569892dfbae5172702b7528ae06cc8
2102	1	nitsugya	niˈʦugja	v	say	1	f	vulgar	b7d697fe497aa28cca8f26aeb21b8b3368fdf942
2103	1	nitulch	ˈnitulʧ	n	judge	1	t	vulgar	47b540e772f674af4881112bb90bead150169f49
2104	1	niws	niws	v	borrow	1	f	vulgar	8690446c6df09a8f1718ccf08fad47e0b157b25c
2105	1	niwts	niwʦ	v	dare	1	f	vulgar	47205efee8eabaf4d410e5047c1bc065a4b95452
2106	1	no	no	adj	social	1	f	vulgar	18f6044f29abba40fbacc057cac1fb3d6fb22c08
2107	1	no	no	det	their	1	f	vulgar	23ba04416babfa98da11e8d2eb9c8f47f1442c01
2108	1	nob	nob	v	perch	1	f	vulgar	ebef1f9cb76f2f7339bca0f8c82ed8986146bc06
2109	1	noch	noʧ	adj	practical; pragmatic	2	f	vulgar	16c8a451f318f1173bf0c0cd840ce4215142b128
2110	1	nochikha	noˈʧikha	n	sock	1	t	vulgar	1a996ca746553c3f1821c36d89b147306dc7003f
2111	1	nodn	nodn	v	shock; startle	2	f	vulgar	10e433ea99d7e3c8fbb37283dea52a8379f0c87b
2112	1	nog	nog	adj	swift	1	f	vulgar	e686645ac54ed6303cef7c1c34b73830958b4a3e
2113	1	nogye	ˈnogje	n	campaign	1	f	vulgar	e13cefa28b3e5beed9ece8d4d8467a169b55ded2
2114	1	nogyi	ˈnogji	v	love; admire	2	f	vulgar	a6f1371b1376644f7697c0c667b57de7665f0548
2115	1	nogyi mbani	ˈnogji ˈᵐbani	n	romance	1	t	vulgar	331ebee27a395382fdddd4f5394d007ac333da28
2116	1	nogyilch	ˈnogjilʧ	n	lover	1	t	vulgar	e961efbce103dc6e30bd64d3fc5ec568c67b1e9b
2117	1	nohisu	noˈhisu	n	dog	1	f	vulgar	bdab6a595fadab5d560da12120f90650fd71162d
2118	1	nohisu esk	noˈhisu esk	n	fox	1	t	vulgar	8e4ca420808a847f63a08c5b1c3d9530be1cc7fd
2119	1	nok	nok	n	sponge	1	f	vulgar	550c53433a103932954b1383e92f92e0ff937c6a
2120	1	nokh	nox	v	groan; moan	2	f	vulgar	f2a93957fa64d39a63393e4cdaaf275995371901
2121	1	nokhablodi	ˌnoxaˈblodi	adj	cheap	1	t	vulgar	cad247610664b4cdae1ecff3a4ebf07e2873fc26
2122	1	nol	nol	n	hag (old woman)	1	f	vulgar	0846718c25382e5d2b4c451d5eabad83d1d174ed
2123	1	nolb	nolb	n	daughter	1	f	vulgar	d9af50f39d47681095aae941f10b3dc38c9d69f5
2124	1	nold	nold	n	present; gift; souvenir	3	f	vulgar	78e842e11070f054c194dd7fc6c4d9de150b5166
2125	1	nole	ˈnole	v	amuse	1	f	vulgar	220e612c1efd1cf679c0ddf0f738516e286125c1
2126	1	nollusk	ˈnollusk	v	drip	1	f	vulgar	63d7b8e08c719f2266da64691da249fcb93be223
2127	1	nolp	nolp	n	legend; myth	2	f	vulgar	1df4a13a6aaa8cbeacd5b6d2742ccd0f5d1d2e0d
2128	1	nolt	nolt	n	post	1	f	vulgar	82e9d13431baadba2b01398e04398ca13841578e
2129	1	nomb	noᵐb	v	ring	1	f	vulgar	d46a4662c57dd1d5666556e53cbc6097e14d2397
2130	1	nond	noⁿd	num	billion	1	f	vulgar	36775552e0ba44572204a269eda908ae8b713b63
2131	1	nong	noᵑg	n	apple	1	f	vulgar	2b15e251c6fc9aa7cedebc2aff02ae62532b5c86
2132	1	nongats	ˈnoᵑgaʦ	n	kitten	1	t	vulgar	6ee726dd9c66408beafdebd2fc7e0ed49b73a391
2133	1	nonkh	nonx	v	assign	1	f	vulgar	45053b636f65cac4a4ec4f16b96d8902b7e6775d
2134	1	nonohisu	ˌnonoˈhisu	n	puppy	1	t	vulgar	2919914f07082ef5f5ece7a78ea5c445d537e73c
2135	1	nopkhig	ˈnopxig	n	tribunal	1	f	vulgar	e84ee6e022b4f8b10eaeac944bffcccb179b4bfc
2136	1	nos	nos	v	confirm; validate; verify	3	f	vulgar	ae8a70c462792e5624c574d6f0a5176333943bcb
2137	1	nosk	nosk	n	torch; lamp	2	f	vulgar	6cf6fb56678adc4da818210fc16b917eb81f928c
2138	1	nossi	ˈnossi	n	shelf; rack	2	f	vulgar	484581f704f106e50911b46f3027b571b91e0f5b
2139	1	notdi	ˈnotdi	adj	tropical	1	f	vulgar	6156f3f473eda1fc22b18f2004ceea9fd2a9f893
2140	1	notn	notn	n	property	1	f	vulgar	484ce3092b23668be6cc6fb5f0408c1d9eeaa79d
2141	1	nots	noʦ	adj	medium	1	f	vulgar	6a701e8fb5f71f156fab5cb00b7e9db1389d3ee8
2142	1	nows	nows	n	hotel; inn; lodge	3	f	vulgar	99a5e2d3e97067d2135d987117e92856e0ae0c63
2143	1	noyl	nojl	v	rock (move back and forth); toss	2	f	vulgar	a6ce6d8b3f3a47514a0c48db420b1c5c9fd39aab
2144	1	noyloch	ˈnojloʧ	n	attitude	1	f	vulgar	84d5205db28af9cdc3a5bc361d92291a2258c295
2145	1	noynukh	ˈnojnux	n	heaven; paradise	2	f	vulgar	868acce519f9ecfbb85645cf2ca73e0051e5f270
2146	1	nu	nu	n	space (empty area); room (space)	2	f	vulgar	b84d9a6afd13f08585898a41812b2c2512af78b3
2147	1	nub	nub	n	earthquake	1	f	vulgar	0475778ba88cba8fa79c4460b69c58e744a8d356
2148	1	nubsad	ˈnubsad	n	altitude	1	f	vulgar	4cb1c00780145eee7d7abbf6fbe20d6e6fa77062
2149	1	nuch	nuʧ	adj	even; equal; smooth; equivalent; sleek	5	f	vulgar	cc08f78efdf7b1405c1bdd676af4b5a000e04c8d
2150	1	nud	nud	adj	casual	1	f	vulgar	9a51bf1cde9582750eb2715e9b490e4825b18668
2151	1	nugch	nugʧ	v	inflict; impose	2	f	vulgar	8d7fd9214b62409ef212cb898f8b62611f61cf7b
2152	1	nuhi	ˈnuhi	n	ministry; embassy	2	f	vulgar	c0904059d9182fde93179898e90b019faa0bbdb5
2154	1	nukhnos	ˈnuxnos	v	join; marry; connect; combine; bond	5	f	vulgar	1238bd28994c19b1c823e27a9a31a3138223f456
2155	1	nukhnos	ˈnuxnos	n	joint	1	t	vulgar	625c7af155b4e5737a8f2f122ed30e4fa4efe5f9
2156	1	nulch	nulʧ	n	church; chapel; religion	3	f	vulgar	5b4b449e44d8219cb466f7cc9331c3dee3851706
2157	1	nulcho	ˈnulʧo	v	may	1	f	vulgar	a6c0c31a58598cdd05497fa0cc7d11b86df0c740
2158	1	nulchuyt	ˈnulʧujt	adj	religious	1	t	vulgar	ae465cf525868e2214e253087fb9a36911583c88
2159	1	nulkoti	nulˈkoti	n	reason; logic; rationale	3	f	vulgar	00b2c2b64361e15760c907838b7f36b4313bc9bb
2160	1	nulkotiuyt	ˌnulkoˈtiujt	adj	logical	1	t	vulgar	4eac5edc9c1e9eb9511fa58679ae97f1fe7398b3
2161	1	nuls	nuls	adj	sad	1	f	vulgar	6b6ef5b793693e6727492de034b619d4c1d2735d
2162	1	nult	nult	n	lens	1	f	vulgar	a13aa24680fb93172d98247cc1e9b94fdf278e95
2163	1	nults	nulʦ	adj	immune; exempt	2	f	vulgar	720c2f2c49ab858a8190a91104f4d8e6969cdff5
2164	1	numb	nuᵐb	n	sun; light	2	f	vulgar	ced338c75c0611af0286fd0b22194d41c62ce3f3
2165	1	nunche	ˈnunʧe	prep	beside	1	f	vulgar	f11b0cfafe9df3a30d26aab71e2fdcb26819de57
2166	1	nund	nuⁿd	n	curtain	1	f	vulgar	56877910e525b5da932f7f7e78900ed17fafc1eb
2167	1	nunpo	ˈnunpo	n	jar	1	f	vulgar	76b5077712c637c8a9c3d0ddada39702a213f89d
2168	1	nuns	nuns	adj	gross	1	f	vulgar	577c20e65d720bf538ac2c9b06cfe583d8a3208c
2169	1	nunw	nunw	n	bureaucracy	1	f	vulgar	00af3d895aec1da0eed79dc809c2c9a73179050f
2170	1	nus	nus	adv	either	1	f	vulgar	d202054484167fbc46c80008c4f882fe54dbcf3e
2171	1	nusk	nusk	n	list	1	f	vulgar	90c94885355967241e73e5e9e20aad057e590b89
2172	1	nusk anw	nusk anw	n	menu	1	t	vulgar	f095f5b14be52846c190860b5317ebdf20f1e969
2173	1	nuts	nuʦ	n	orchestra; choir	2	f	vulgar	e65f51155d1d98b0f9c2033f9efcca5b75a8e0d2
2174	1	nuyi	ˈnuji	v	invest	1	f	vulgar	f0ce2079e2aef153e8351299f32994296c86f3fc
2175	1	nuyl	nujl	n	card; ticket; voucher; sheet	4	f	vulgar	3a6c4b898bb0a9f11bac19155b7488533d5c6e99
2176	1	nuyt	nujt	adj	evil; mean; rude	3	f	vulgar	2a67530af95fab051b06137faaa320ff541e0d8a
2177	1	o	o	v	do	1	f	vulgar	5fde754720189db5d46a1a9c31f45db53fb72de1
2178	1	o	o	det	your	1	f	vulgar	c293cf1236baf72d67215a8cab21c9796ea8658b
2179	1	ob	ob	n	loser	1	f	vulgar	59f1b50b8e99fe2797f5e8d7e7d017ef6740a8e9
2180	1	obinde	oˈbinde	v	contrast	1	f	vulgar	9f66704ca6639f101d34392d0544a98f1d409a0b
2181	1	obn	obn	v	weave	1	f	vulgar	19121756babb6b78c151fda194a40cfd1f8398c0
2182	1	obo	ˈobo	v	consult	1	f	vulgar	83ed66b3918689c7d54a0566dacb25988051c26e
2183	1	obsal	ˈobsal	v	serve; treat	2	f	vulgar	237e4365e5778863134c79f4df16f29881ff3f88
2184	1	oche	ˈoʧe	v	sleep; nap	2	f	vulgar	c6a4e5fbf34a915efdd0f126cb1378004db3db9a
2185	1	oche	ˈoʧe	n	sleep	1	t	vulgar	057ee419e72e4cf1cde67e40f93090b6cc59d61f
2186	1	ochelb	ˈoʧelb	n	caterpillar	1	f	vulgar	a629cb72e1258b6d5412b9f71eebcfc9fa7cae0b
2187	1	ochsing	ˈoʧsiᵑg	adj	nasty	1	f	vulgar	a34d46c87b859de205072e6f4de0f25628ab482c
2188	1	odn	odn	prep	down	1	f	vulgar	cbfb3723c331e08e9641da6eb5c9dabc4e81c4d6
2189	1	og	og	v	be (age)	1	f	vulgar	53dfb4d70bdd780a331cfff29ee422d38301af53
2190	1	ogch	ogʧ	n	egg	1	f	vulgar	a90bfd9dbc1b5db13af175ec9914f69ee64385ed
2191	1	ogdub	ˈogdub	n	trousers; pants	2	f	vulgar	fabec9e22886310dd40d4288831bf1e1c0b6410f
2192	1	ogi	ˈogi	n	disaster; catastrophe	2	f	vulgar	86543ab168acbbf264f39494593393561772bc52
2193	1	oguyl	ˈogujl	n	kind; type; breed	3	f	vulgar	df54bf8406472e450b94bd6d6d1b9892369fac49
2194	1	oguyl kulka	ˈogujl ˈkulka	n	prototype	1	t	vulgar	109954dfb35f2b28015e9ed10a0e3b18d570520f
2195	1	ohba	ˈohba	n	matter (substance; material); content	2	f	vulgar	bbead2d005a501d5c05c4bdd85542905862050bb
2196	1	ohkuk	ˈohkuk	adj	obscure	1	f	vulgar	f5af9ff7dd09b6c61c41b5ecc56e591651df19bd
2197	1	ohlu	ˈohlu	v	enforce	1	f	vulgar	69d4f3deb45f1d6f42ed99f9898ccf8f13fd52cb
2198	1	oho	ˈoho	v	learn	1	f	vulgar	c7722a8da480ba8d4e0015c4c3c98d6fc2475f46
2199	1	ok	ok	v	let; allow (let); approve; tolerate; enable; permit	6	f	vulgar	4cee08dd9d9c6a4d45b16c5755542ffe8c27a091
2200	1	okh	ox	n	chin; jaw	2	f	vulgar	76682d2d270a229c9d78ade922ace96afee32c23
2201	1	okha	ˈokha	v	compare	1	f	vulgar	5e2ff925a8b37f59641ee0f1a6f96ff358118ca3
2202	1	okhsa	ˈoxsa	v	insure; assure; guarantee	3	f	vulgar	1f9d0b3a084f707b57a5d64c28827d466f69dfa9
2203	1	oki	ˈoki	adj	naked; nude	2	f	vulgar	af54bc98ea8b115122a1e67f61b30404d67bc39c
2204	1	ol	ol	v	focus	1	f	vulgar	02e0847f8315d7e2bf747cb7912bba48d2d5b9bb
2205	1	ola	ˈola	n	civilian; citizen	2	f	vulgar	15c08547765c489089119e659997f155d3e47bfd
2206	1	olch	olʧ	n	paradox	1	f	vulgar	ad08e79019cc74c4c82ae1366a855db3a90d9793
2207	1	olkig	ˈolkig	n	soap	1	f	vulgar	1500f433b23665ff813f121d3e6898e4cd773dfa
2208	1	oll	oll	n	body	1	f	vulgar	73ce20ddb1745afbe859ab9faf8ea9469a5bed3b
2209	1	olli	ˈolli	n	trailer	1	f	vulgar	b449f741cc18de97644912cac1832e5dfb69270a
2210	1	olp	olp	v	scrub; rub	2	f	vulgar	f00ccbf6cd5672c32268151e680ede9c9a6174f1
2211	1	ols	ols	n	pulse; rhythm	2	f	vulgar	2d6347636f5863dea5e8c792b2e0e9b6b00216c7
2212	1	olt	olt	v	tackle	1	f	vulgar	1cadb12bfb2ab8e97558eda4c80f8d813aacb15f
2213	1	olts	olʦ	adj	tired (needing sleep); tired (needing rest)	2	f	vulgar	885eff552cf9b5cd4496c3f0c049dbf5ad1186ec
2214	1	omb	oᵐb	n	throne	1	f	vulgar	f4f13ff658103f836e5d06e0884b5540530828ae
2215	1	ona	ˈona	v	cure	1	f	vulgar	7af41f38dd2db64f21051a35dea08cfb52a01b76
2216	1	onchiptu	onˈʧiptu	n	match (game); contest	2	f	vulgar	22f39a7b5ddda49b311c09311e4dd7ff6f014bbb
2217	1	ond	oⁿd	v	spin	1	f	vulgar	f96b0e60ad1eccaab92ce72709621d29823da59b
2218	1	onda	ˈonda	v	deny; contradict; veto	3	f	vulgar	46ca953973aa3225f08e69f43db0448d40a4b423
2219	1	ondu	ˈondu	adj	fair; just; moral	3	f	vulgar	c1154cf030067d2d1501398260ad238ecdd257ee
2220	1	ong	oᵑg	n	shovel	1	f	vulgar	64bea9d4ea5774bcc9fdbccb45fa54668937d345
2221	1	ongi	ˈongi	n	dynamics	1	f	vulgar	60c82f6f1ae4b89bcca0507055ba2fdd9feb09c8
2222	1	oniwki	oˈniwki	n	vanilla	1	f	vulgar	e7d0f2fde76dcc3966e1c8bb83c6ac9225525e86
2223	1	onkh	onx	adj	holy; sacred	2	f	vulgar	7ca0cc272192f0fdb9468427c6353a7748edc917
2224	1	onpe	ˈonpe	n	tear	1	f	vulgar	976d5a59c73c6170540aa1496d019ae93acd2912
2225	1	ons	ons	n	schedule; roster	2	f	vulgar	f64d98b4e37041bdba1c4b33292dba013ad4a72b
2226	1	optulhuns	opˈtulhuns	adj	nervous	1	f	vulgar	5accdb1e5016399121d8b8773e32b74fc460f9ea
2227	1	os	os	v	cross	1	f	vulgar	3912b11b01f16e56ddfdfa156fa8252c752deb59
2228	1	osawts	ˈosawʦ	n	scrap	1	f	vulgar	5afac5e05eb65d6c88a5b8de66d24f89b51f4d33
2229	1	osk	osk	n	stem	1	f	vulgar	1202e66d4be1154d423b3869c5da700e3f535410
2230	1	ossu	ˈossu	n	spinach	1	f	vulgar	18667b379ac0f0f821a7e3d87b0dc63f66c2c11f
2231	1	ost	ost	n	canvas	1	f	vulgar	bd48d278dca7203aa80de4a9f611a1e988bf6447
2232	1	otkad	ˈotkad	n	shelter; bunker	2	f	vulgar	dd0887352cdbff1f9a1494be33ec867f028f974e
2233	1	otn	otn	v	screw	1	f	vulgar	08a6768e344b0835e318c464ba5cb4c306393091
2234	1	ots	oʦ	v	stay; remain; persist	3	f	vulgar	e1feea2a8cdd2616b3bc1cb76105e5a866f14cd0
2235	1	otsak	ˈoʦak	v	improve; enhance; amend	3	f	vulgar	3b67f4d6dc8f1efc56636c77a39925ad81dd23f1
2236	1	owch	owʧ	n	castle	1	f	vulgar	d384d00da38f53e570d2a018ac994bda25eff2bd
2237	1	owpeytu	owˈpejtu	n	pedestrian	1	f	vulgar	af2c1e52ee457d954b4668dd7804ca67d3f08892
2238	1	ows	ows	adj	loose	1	f	vulgar	527688c3b1b6ff67892fb06b212742dd254814f8
2239	1	owte	ˈowte	n	shrimp	1	f	vulgar	622f584fdc0a196eb61d87020ddccf1e49f0fce8
2240	1	owts	owʦ	n	symptom	1	f	vulgar	b6661d21b3505ad6ebc27f0c44a2dd7fecaa572a
2241	1	oyt	ojt	n	logo	1	f	vulgar	1c844aa756704e9e27e3475b592374e79245f3ae
2242	1	oyti	ˈojti	adj	pregnant	1	f	vulgar	4a2589a04d5a96325d65ce946ff34c1a2fad2148
2243	1	tsa	ʦa	prep	by (using the means of); by (using a route)	2	f	vulgar	23b4cb9f1a7c079d15540daf107cf5bab3805e50
2244	1	tsab	ʦab	v	shift	1	f	vulgar	57f7519b000e11f5c4fe0b41007de177770aaaf0
2245	1	tsabe	ˈʦabe	n	cupboard	1	f	vulgar	9eb737bc104886284144afb15f44eca7abd0db10
2246	1	tsabn	ʦabn	n	research	1	f	vulgar	cad6b1cfd16fd4eb22d66800ae711f602f45be50
2247	1	tsabn	ʦabn	v	research	1	t	vulgar	905231206e26030066f8a56cebdcdaadc209c6d8
2248	1	tsach	ʦaʧ	adj	sweet; delicious	2	f	vulgar	7fc536826ba83387df03dfef191a05b1f0adc899
2249	1	tsachsats	ˈʦaʧsaʦ	v	command; dominate	2	f	vulgar	c44e26cafece14fd9d8f49bf9b338263a3a374f4
2250	1	tsad	ʦad	v	go down; descend	2	f	vulgar	95c5e206e9999d68ce4fef747198073c63e51b9c
2251	1	tsadn	ʦadn	n	constitution	1	f	vulgar	e420ffc769c0cdd1ff062ce1e63a1f27f4915487
2252	1	tsadya	ˈʦadja	v	clear	1	f	vulgar	832c5d4fde1e4a40fa9f5b90fcc91963a0bb1a1b
2253	1	tsadyeld	ˈʦadjeld	n	row	1	f	vulgar	79d2a31e65321263ebf06b6594e5680bc21d70ac
2254	1	tsahe	ˈʦahe	num	thousand	1	f	vulgar	66426dac9f3720d6935f3f56e9e86bf87d091638
2255	1	tsahlilhis	ʦaˈhlilhis	v	haggle; negotiate	2	f	vulgar	dd807aeea7180a71155c7ed69aa85a6cd85f1e63
2256	1	tsakh	ʦax	v	achieve; accomplish; work (have desired result)	3	f	vulgar	52f1238307ff747d7fcd4199157c11ae879bc18e
2257	1	tsakha	ˈʦaxa	n	vest	1	f	vulgar	3ddcdb3299b17d0828cfbfbaa60922a032ce905c
2258	1	tsakhgo	ˈʦaxgo	n	tactic	1	f	vulgar	9078e8ed6433f52c6c427aa6322d04b0e19d4e38
2259	1	tsakhsu	ˈʦaxsu	n	compound	1	f	vulgar	6dafddb2abe4cbbec142d6563fae979dcea94d58
2260	1	tsakna	ˈʦakna	n	task	1	f	vulgar	d35c30e5874d111db379763a4ab168066d7a624e
2261	1	tsaku	ˈʦaku	n	border; boundary; margin; verge	4	f	vulgar	400b12bb982c18c0662a106ef654780ea1d437d9
2262	1	tsal	ʦal	v	close; shut; block; deter	4	f	vulgar	c28fe0ac117df9a55a044b8049d876731ea2cbce
2263	1	tsalayk	ˈʦalajk	adj	past	1	f	vulgar	cb2f13b4264b60b6875a9b2e061d6d5596a8b0e7
2264	1	tsald	ʦald	adj	pretty	1	f	vulgar	c9c0659ef381fef1583d1cc83dcc8b7a73c80b1f
2265	1	tsall	ʦall	adj	fun	1	f	vulgar	e3a3255e604501c41e85147c93643e7b45dcbe15
2266	1	tsalts	ʦalʦ	adj	full	1	f	vulgar	792aa7b2e566abfbf17d519902b0db2f03f311d1
2267	1	tsamb	ʦaᵐb	v	tremble; vibrate	2	f	vulgar	a2f38799de3226558e09e61238828fc3993836c9
2268	1	tsand	ʦaⁿd	n	pasta	1	f	vulgar	399583e60ea7d8122dba01b35d7a46b69c366317
2269	1	tsandins	ˈʦandins	v	lean; tilt	2	f	vulgar	566ee955c7da8983d771e7f2986b7d85493127d4
2270	1	tsando	ˈʦando	v	confront; resist	2	f	vulgar	f1e91b58b282e641e66a6bb9c04945b2eae2aff9
2271	1	tsando	ˈʦaⁿdo	n	abdomen; midriff	2	f	vulgar	7c89f7ed1b4a16ac6ebbe48fcc271987cfe8319c
2272	1	tsang	ʦaᵑg	v	limp	1	f	vulgar	f4ede58986b968a01e68cce17f0af1b031dd0d88
2273	1	tsangi	ˈʦaᵑgi	v	guard	1	f	vulgar	e01f4c1cda429e7c62ceada55d2283c0339b3719
2274	1	tsango	ˈʦango	n	pepper	1	f	vulgar	c8dcb3ef15a3d9a65c020b7a049933761bceacc4
2275	1	tsanild	ˈʦanild	v	astonish; shock	2	f	vulgar	1c62a184d35eb39e3e6fe1e3375a3e214a642495
2276	1	tsanpe	ˈʦanpe	n	bud; fetus; embryo; spark	4	f	vulgar	7816b6dc7d1b89053fc4333ebbef009c27691972
2277	1	tsans	ʦans	n	idea; opinion; concept	3	f	vulgar	a561b5d90cd69777d34a36ab131e554649d2a334
2278	1	tsanw	ʦanw	v	possess	1	f	vulgar	af69d736510b84ed42010cc11c831c4cdf769759
2279	1	tsapyu	ˈʦapju	n	motif	1	f	vulgar	8230404ba8ab1eb6f04eff00245d2aef82bb08b5
2280	1	tsas	ʦas	adv	already	1	f	vulgar	a9cbd1b1f8abeb9c0fac8fbbb37675718627aaf9
2281	1	tsasok	ˈʦasok	v	mark; stain	2	f	vulgar	2cf57fac7b767449f2edc9835fc2db38ae185c61
2282	1	tsate	ˈʦate	v	sweat; work (toil)	2	f	vulgar	f1146e3db2ca9c2e394de1eff38160a56108dbce
2283	1	tsatn	ʦatn	n	update	1	f	vulgar	db9103504a4051731b63d49891e138ca0bbf201e
2284	1	tsatols	ˈʦatols	v	explode; blow up	2	f	vulgar	0bc6b7d9f28e28e45c06e7e547e939ac329402a3
2285	1	tsawa	ˈʦawa	v	inherit	1	f	vulgar	e6172fa97b8cb1bf1febbc1047f8c7af3e21fff9
2286	1	tsawch	ʦawʧ	n	wardrobe	1	f	vulgar	0323ca44d859f058937948d6e9746ea4761a3c58
2287	1	tsawse	ˈʦawse	n	draft	1	f	vulgar	eb9812af84888dcdaa0414356459711c99eb2994
2288	1	tsayk	ʦajk	n	wizard	1	f	vulgar	f349ae5ddef2e26172413e1b5bea48eb67b10c06
2289	1	tsayl	ʦajl	v	reach	1	f	vulgar	9add2e8ae8c05d9b239a0af28d553e825887a8e4
2290	1	tsayli	ˈʦajli	n	lobby	1	f	vulgar	4fff9cbb0fcdbda7b2b343344f51429419006f07
2291	1	tse	ʦe	prep	against	1	f	vulgar	4f663bbc451f519a5bffb6a5ff665fd80666f081
2292	1	tseb	ʦeb	n	prey	1	f	vulgar	bfaa4d8136f77d79275b18a98acf513f2794c782
2293	1	tsebn	ʦebn	n	hedge; shrub	2	f	vulgar	d1e2ad6a0471c822c201bcfa8d85f187fcb8dd64
2294	1	tsed	ʦed	n	country (nation); nation	2	f	vulgar	75c26a42a193880ff05c85084523082916ef9439
2295	1	tsedn	ʦedn	dem	that	1	f	vulgar	1bd0bc97166a73e54bffd8f0a21700cdae22e435
2296	1	tsedn	ʦedn	pron	that	1	t	vulgar	dc4c420da58db3182b97a41ad105eacf88d47865
2297	1	tseduyt	ˈʦedujt	adj	national	1	t	vulgar	c6d80a857d7825f1b63d837d750fa6c561a09b4a
2298	1	tsedyes	ˈʦedjes	n	bay	1	f	vulgar	566b71b03faaa8637a9f239268431b2ce5f356a4
2299	1	tseg	ʦeg	adj	available	1	f	vulgar	df24a54c9ea54ccb24eecdf5a19811b393ee3dd0
2300	1	tsegch	ʦegʧ	v	march	1	f	vulgar	f33887d68b80abc61d69f8402ce94d9d71a38630
2301	1	tsegins	ˈʦegins	n	miracle	1	f	vulgar	357a866609359ab09da0bdeee0ebbcda597d0311
2302	1	tsehbu	ˈʦehbu	n	composite; hybrid	2	f	vulgar	22a89c9c8172de62d27ec71cb10b6559dce65e9d
2303	1	tsekh	ʦex	v	fuck (slang)	1	f	vulgar	ebe4a730a58bf0872cc846a89c3507364c952c2f
2304	1	tsekhkust	ˈʦexkust	adj	slow; late	2	f	vulgar	5dac0ac45f4dda3ed9678acdc8159c67004fedad
2305	1	tsekhkustisk	ʦexˈkustisk	adv	recently	1	t	vulgar	196207a9fe3b9563cdd076502cf19e0d6b66faa2
2306	1	tsel	ʦel	v	inquire	1	f	vulgar	81bd0f7eae938fa8091a7a6dd5b30b4bf56f29a3
2307	1	tselhatto	ʦelˈhatto	v	employ	1	f	vulgar	8efbfbe74e55b059942ea48bb00fa0142bb8adec
2308	1	tselhattolch	ʦelˈhattolʧ	n	employer	1	t	vulgar	5f5418453720c7e622c59fbc4d506dbcbc212828
2309	1	tselhets	ˈʦelheʦ	v	intend; mean (intend)	2	f	vulgar	d050be7af53ab35cc82b4dad622aaaef3d8bd85a
2310	1	tselkh	ʦelx	v	scramble	1	f	vulgar	371c68833fc0e46cd03de5ea7f40aad63f40d095
2311	1	tsell	ʦell	n	race (ethnicity); ethnicity	2	f	vulgar	a252c0692150aff4107b890eb7d5ebc6b49818e5
2312	1	tsels	ʦels	n	rank (military); rank (position)	2	f	vulgar	a4f257017b8c6cb02b69b8fd3b35e39131bfd2e2
2313	1	tsemb	ʦeᵐb	adj	new; recent; current	3	f	vulgar	50f63967115930058959b6003318330e446a89de
2314	1	tsend	ʦeⁿd	n	color; hue; paint	3	f	vulgar	48b0f185ca015db187fb0ff68625f0fd71a38469
2315	1	tsenes	ˈʦenes	n	interview	1	f	vulgar	5200ebbab8571c0bdd31974c343394a5ff86ca36
2316	1	tseng	ʦeᵑg	v	experience	1	f	vulgar	1ac7d8dea282711a44d24cf8926baf873ee1c091
2317	1	tseng	ʦeᵑg	n	experience	1	t	vulgar	c5d344bb1e2a33df7b86929eebc2eb911d2ecded
2318	1	tsengi	ˈʦeᵑgi	n	cotton	1	f	vulgar	e0c0c670dcdf9f1a05bf9bd7768fe7abbe7adfbb
2319	1	tsenkh	ʦenx	v	catch; capture; seize; intercept	4	f	vulgar	737b9bbaa281d9b0e90775fe79101d7bc60927f5
2320	1	tsenw	ʦenw	adv	etcetera	1	f	vulgar	707dc15d2d35b94713a42f2750d4ca43d2561bb7
2321	1	tsenwa	ˈʦenwa	n	park	1	f	vulgar	9a8f628c3cd8e655127103a3b75028b171c061b8
2322	1	tsenyi	ˈʦenji	adj	selfish	1	f	vulgar	357932fa08534f92a4c43dd789970be149987faa
2323	1	tsepnu	ˈʦepnu	v	bust	1	f	vulgar	b337631cb15f8d100a84fb796083fe1566c4dacc
2324	1	tses	ʦes	v	mock; imitate	2	f	vulgar	7191f5755a62cf1e6a431f0fd048be57f8a40264
2325	1	tseso	ˈʦeso	v	respect; admire; worship	3	f	vulgar	c8d4d253e9b7c5955cb51b399d8184ca91306038
2326	1	tseso	ˈʦeso	n	respect	1	t	vulgar	ed51ecfc4eab02553a20376cce4d1a636652688a
2327	1	tsewch	ʦewʧ	n	noon; midday	2	f	vulgar	a4f8ad4efc0f73bf3136db5b9240179b2952af10
2328	1	tsewch tsunw	ʦewʧ ʦunw	n	morning	1	t	vulgar	5f08c05c5f3e73c8ac6c31d66424c55510a9becd
2329	1	tsews	ʦews	v	growl; grunt	2	f	vulgar	aaf5671c3d8bc404d9acdcd1b6185b81c2cea07d
2330	1	tseylis	ˈʦejlis	n	pest	1	f	vulgar	403e544ef9f43011d658dc690cf1d166118b2fa0
2331	1	tseyt	ʦejt	v	alert	1	f	vulgar	d18a51963e2e4d2a07ec3ee838cc874546631273
2332	1	tsi	ʦi	n	fat (component in food)	1	f	vulgar	3c1ed03cde84484721142b507c75184b5436c3f1
2333	1	tsi	ʦi	pron	you all	1	f	vulgar	3a98e9764d831614cb7489b3ef4ba78b9742720b
2334	1	tsib	ʦib	n	clock	1	f	vulgar	da044f8778c740dcc5c78c7508221a3e7b7b7c0c
2335	1	tsich	ʦiʧ	v	manage	1	f	vulgar	7d77be73c44da33d99c645ebcc8eb8646221dbfa
2336	1	tsichulch	ˈʦiʧulʧ	n	manager	1	t	vulgar	2f644e2c6d1232993d4bf6f315db614ef87a5b5d
2337	1	tsidn	ʦidn	v	flee; retreat	2	f	vulgar	1a59fc92b00663cc73238b7ee4b79ad171436076
2338	1	tsig	ʦig	det	every; each	2	f	vulgar	55492f7aa28513975f6d0bc36c12f07734068a73
2339	1	tsigdetche	ʦigˈdetʧe	n	spider	1	f	vulgar	18d259d0823377e37cdfa2ca8923ed2a75edaab3
2340	1	tsigi	ˈʦigi	n	puzzle; mystery; maze	3	f	vulgar	178758a66893386721ab6bc7498b57426a57029a
2341	1	tsihek	ˈʦihek	n	metropolis	1	f	vulgar	a2e4f13d83d2d6196e7f991ddc1b4f6a3327948c
2342	1	tsihi	ˈʦihi	adv	yesterday	1	f	vulgar	dafd6c9a6acef414ff527f1e9c9dc1e3ab3c4284
2343	1	tsihwatgu	ʦiˈhwatgu	n	ant	1	f	vulgar	9184554db432475d38e25c29509f1a888e961425
2344	1	tsihwu	ˈʦihwu	n	authority	1	f	vulgar	32e9a6325da1dfc597d34508d700b584eeb4190b
2345	1	tsihwuots	ʦiˈhwuoʦ	v	authorize	1	t	vulgar	9520edfa81ebb9736a651ae7c044ead81a84e5f2
2346	1	tsik	ʦik	v	search; look up; explore; scan; hunt; seek	6	f	vulgar	0ed35dc21a5580908950273287c4f38bc56c6ec9
2347	1	tsikh	ʦix	n	triangle	1	f	vulgar	4971957d698a0d3b8d2b41663262e94f6f24fbeb
2348	1	tsikheb	ˈʦixeb	n	lime	1	f	vulgar	ce2754a9b25056da0bc87bf856fd471dfa4314e2
2349	1	tsikheg	ˈʦikheg	n	faith	1	f	vulgar	f5c2055521de3f7a9363fdc970b5a07695838f7b
2350	1	tsikhuyk	ˈʦixujk	v	pat	1	f	vulgar	a1fc5e72644028d9a947bcdc8cf4348a440942ab
2351	1	tsiksa	ˈʦiksa	n	flood	1	f	vulgar	735133436dc5e9d27f95ce8c5840596fb0736961
2352	1	tsiktsag	ˈʦikʦag	n	rumor; gossip	2	f	vulgar	9f79dd150fe13f7857101834b6c9b935239fa8c9
2353	1	tsikulch	ˈʦikulʧ	n	hunter	1	t	vulgar	9facc58d0821d8c1da5f06570eeb094e1506d087
2354	1	tsil	ʦil	n	situation (circumstances; context)	1	f	vulgar	1976d23bc70b80ca9582cd2ea9b0271b8e24eb42
2355	1	tsilb	ʦilb	v	tolerate	1	f	vulgar	18942e8b430189da51e62d78631bbf7245874ecd
2356	1	tsilch	ʦilʧ	v	rest; relax; nap	3	f	vulgar	9509205d24cd791ad5e1b53a83c9bd7a5ebe4e79
2357	1	tsild	ʦild	adj	able; capable; competent	3	f	vulgar	6efa721da297ea3a8d513d945680e118edc17d4b
2358	1	tsill	ʦill	n	site	1	f	vulgar	063fff3e0a64718a3854b1728b1fd7808f725843
2359	1	tsillets	ˈʦilleʦ	n	lot	1	f	vulgar	2797962f322b8228fa8d7c1c759b321e8e4718ef
2360	1	tsillod	ˈʦillod	v	advance	1	f	vulgar	0bf2af5c698761f7e24eb119f3a2ed623ee1fea2
2361	1	tsilp	ʦilp	adj	civilized	1	f	vulgar	453189bdc15bf151ffda9a521e539f8e94afd930
2362	1	tsils	ʦils	n	appetite	1	f	vulgar	8c14de17af895eee8a320650bbef61a70f4a7959
2363	1	tsilt	ʦilt	n	nature; environment (natural world)	2	f	vulgar	10a18d468bac34886a4a864f8321b27773b683b4
2364	1	tsilts	ʦilʦ	v	hang out	1	f	vulgar	7745bc6e28a09aa9a52e4521ecb565311d9250b0
2365	1	tsiltuyt	ˈʦiltujt	adj	natural	1	t	vulgar	6b6ccc4936094d7582e3b07a6034c333e74446ab
2366	1	tsimb	ʦiᵐb	adv	tonight	1	f	vulgar	d63fdb01f60dbfb7ce7191266b8922939e87e35b
2367	1	tsina	ˈʦina	n	continent	1	f	vulgar	dc8377d3600c5c2cf43d2982f7b6a852bdee782e
2368	1	tsinbi	ˈʦinbi	n	militia	1	f	vulgar	5b88b57a3bc17e8c7be12493c9998bc17578068e
2369	1	tsinkh	ʦinx	adj	innocent	1	f	vulgar	f0f1371022e093760590187cb8337d72c8ebdbd8
2370	1	tsinni	ˈʦinni	n	locker	1	f	vulgar	b9112b4a8c5b29960de03be7d6dbb7c6b8c1a013
2371	1	tsinwa	ˈʦinwa	v	reconcile	1	f	vulgar	d7840d63bb9384ca0b2c983ddf5558b28fdc02fb
2372	1	tsipno	ˈʦipno	n	coral	1	f	vulgar	2dabd18358c8444acb4fa0e1914e9c86a8a4755a
2373	1	tsis	ʦis	n	present (time)	1	f	vulgar	3327e9d404ccad6e61b4ce78b8489429f9f1962f
2374	1	tsiseld	ˈʦiseld	n	territory	1	f	vulgar	fd3e658f4ed4bb2ba9f5adbb95f7498330084af9
2375	1	tsisk	ʦisk	n	book; novel; fiction	3	f	vulgar	56af5da703c54d0d8d9e2e57df0ff3511d7b5896
2376	1	tsisk ewch	ʦisk ewʧ	n	notebook	1	t	vulgar	09b0913aff1c9bef6b46914f37188e396d2db069
2377	1	tsiskuk	ˈʦiskuk	n	library	1	t	vulgar	c5a5041250078e35c9359fce726ac562d1acfff1
2378	1	tsist	ʦist	n	tooth; tusk	2	f	vulgar	362b5dd651bf2b3e0968131fcbb52cabc955910b
2379	1	tsiswi	ˈʦiswi	n	arch; arc	2	f	vulgar	f7b6d3a45a901e40da6958ec3b0a1fd580760e2b
2380	1	tsiswi nak	ˈʦiswi nak	n	rainbow	1	t	vulgar	201aa7fa447a4561aa32b20e40f4a44b8183a938
2381	1	tsitbu	ˈʦitbu	n	molecule	1	f	vulgar	5ea2902ccda187ef87fdf44211adc277d6ca70b3
2382	1	tsiti	ˈʦiti	n	navy	1	f	vulgar	47a59b4c8549027994f4fa18d768053ce182311e
2383	1	tsitko	ˈʦitko	n	government	1	f	vulgar	ca83aceffc22108c14c5ed719297ac30089b34aa
2384	1	tsitkoots	ʦitˈkooʦ	v	govern	1	t	vulgar	a8bbde3c69e572fcbbe99a2f564c27e2190c1cd2
2385	1	tsitn	ʦitn	n	month	1	f	vulgar	98600f7ec6ca64b27827e2959c6eaba90fb349ee
2386	1	tsitsodn	ˈʦiʦodn	n	maximum	1	f	vulgar	8ca4107952a8ebbd4b24ff2cb29da0113af23bb8
2387	1	tsitsuktsa	ʦiˈʦukʦa	n	scissors	1	f	vulgar	63ea4025ddb64f8b52690fb90da82390b1bedfde
2388	1	tsitya	ˈʦitja	n	community	1	f	vulgar	862af36724ba7b449eacd1846e0c59743afc5e2a
2389	1	tsiws	ʦiws	v	smirk	1	f	vulgar	d5234105aa47c5b963d9e8765b18c7caaf06b914
2390	1	tsiwti	ˈʦiwti	n	hatch	1	f	vulgar	675bf9849522bd284458bace338ce7d0ddf1a011
2391	1	tsiwts	ʦiwʦ	n	scale (instrument for weighing)	1	f	vulgar	3726f9334c326eaff2971e6c39feba93ff2a9850
2392	1	tso	ʦo	v	try (strive); struggle	2	f	vulgar	1f6ab4e2b70936df296d8cbba4c008b8c4dbb618
2393	1	tsob	ʦob	adj	blunt	1	f	vulgar	8913c3d99eb8f98178b33beb63dd6ae5de895f35
2394	1	tsobilt	ˈʦobilt	n	wealth	1	f	vulgar	7003382909ffc4980bbcb987eaa587f69da0544a
2395	1	tsobn	ʦobn	n	tone; pitch	2	f	vulgar	f8b8c6d015d84dd9456e1df6bf40c9da8c5e608c
2396	1	tsoch	ʦoʧ	n	trigger	1	f	vulgar	988d52face7e128e182c3411b6f0fb384ff4801e
2397	1	tsochni	ˈʦoʧni	n	carriage; cart	2	f	vulgar	72b70d1f31496f2a63ffb45e30fa2cb267cc5bb5
2398	1	tsod	ʦod	n	tail	1	f	vulgar	71e36639ac6d7de1ee8c773e20b64b4513fc47d0
2399	1	tsodn	ʦodn	v	distinguish	1	f	vulgar	b0d4fd708e826e334fe52ef6c8099d7c3c3fabf2
2400	1	tsodyi	ˈʦodji	n	gold	1	f	vulgar	2a067f9467266c6b73fc6c033f5c705c96be8758
2401	1	tsodyo	ˈʦodjo	n	hill; slope; slant; dune	4	f	vulgar	d981be04b1d2f64f63691c55cc54ea7af6783a7e
2402	1	tsogch	ʦogʧ	n	grass; lawn; pasture	3	f	vulgar	3a19ffd0ce42d0589c9688bc7ed86e8477a280a3
2403	1	tsohahe	ʦoˈhahe	n	bracelet	1	f	vulgar	06af93008194b6c665a6240882d8189921a6c39d
2404	1	tsohik	ˈʦohik	adv	barely; merely; hardly	3	f	vulgar	d30fb1e34487a74b9f90638ab52e6be5af3aba8c
2405	1	tsohilch	ˈʦohilʧ	n	clerk	1	f	vulgar	8287571c57e19dfb65477ed4472b4fca17e172cf
2406	1	tsohub	ˈʦohub	n	characteristic	1	f	vulgar	1e22c82792587cd27dcaec9418c4cef55bdb9a3c
2407	1	tsok	ʦok	v	patrol	1	f	vulgar	865c99389668503056f8a53ee4c5ca132c0fd4a7
2408	1	tsokh	ʦox	n	illness	1	f	vulgar	e38e21d07d9ed65dcca55c05c62925820ec1dcc9
2409	1	tsoksu	ˈʦoksu	n	evidence	1	f	vulgar	004bb30cb538604f675ebd49fb371933119290a7
2410	1	tsol	ʦol	n	audience	1	f	vulgar	9c9cd3a56461dae86398a53cc951caf40b37a6ca
2411	1	tsold	ʦold	n	curl	1	f	vulgar	55e77d76017f54629a64f568916f4b94ea2cefbf
2412	1	tsold khoyk	ʦold xojk	n	earring	1	t	vulgar	1faabc0b991849a88e507bd43c51cbd779e5b1be
2413	1	tsoli	ˈʦoli	n	referendum	1	f	vulgar	bad5fff2c78a7a79863864b1d5c347258f4082d6
2414	1	tsoll	ʦoll	n	tray; platter	2	f	vulgar	6406b5118d8e8d698e82e67b1c27f91c26e7247a
2415	1	tsolts	ʦolʦ	n	wine	1	f	vulgar	5e1781675b206c07de77e82ed7eb5671e73840d7
2416	1	tsoltsos	ˈʦolʦos	v	forgive; excuse; vindicate; pardon	4	f	vulgar	0f0bbf8ccc8ed8394683adfa52de7d85862eb885
2417	1	tsoltsos	ˈʦolʦos	n	excuse	1	t	vulgar	7c6b6002eb7ad22304a1863cf5ff6a432892c8e4
2418	1	tsoltsuk	ˈʦolʦuk	n	winery	1	t	vulgar	4104a85a965b35cb6adb69fe7420e98d151acc74
2419	1	tsond	ʦoⁿd	adj	deliberate	1	f	vulgar	d6d1ed993088aa4a4775a6dd4aae1b41ab348492
2420	1	tsondug	ˈʦondug	n	belt; strap	2	f	vulgar	6d5571ab33244a5c8bc59af83780727554b80a36
2421	1	tsong	ʦoᵑg	interj	okay	1	f	vulgar	6dad37bc197f14114f57e31496843c145024d280
2422	1	tsonge	ˈʦoᵑge	v	defy	1	f	vulgar	16cc07951660741afab55e156a6f22af40660cf0
2423	1	tsonguk	ˈʦonguk	adj	ignorant	1	f	vulgar	25d2e9fef2b0cff9f808836f3b730a182e40dfec
2424	1	tsonhe	ˈʦonhe	n	perception	1	f	vulgar	a26c47c0131788f090a30a77d394efe2dad90a19
2425	1	tsonkh	ʦonx	n	contract	1	f	vulgar	4de01e32601780621e57e474df49c2415223857f
2426	1	tsons	ʦons	n	candy	1	f	vulgar	87d1f8e9b9a078626c7637307c00409cadd9bbd7
2427	1	tsopkha	ˈʦopxa	adj	wholesome	1	f	vulgar	2e4cb014c0c4300bbeec41e9f1af956b00135e89
2428	1	tsos	ʦos	n	top; mountain; peak	3	f	vulgar	cbdf75cc5783574e3358ab2881859778c0511cc9
2429	1	tsos khiknawch	ʦos ˈxiknawʧ	n	roof	1	t	vulgar	1c92713fa1b8e9571ce220aac447f99654867bea
2430	1	tsosk	ʦosk	n	staple	1	f	vulgar	63a1ca1e1d5cbe7dc1226cb939fd3a59228c348c
2431	1	tsost	ʦost	n	towel	1	f	vulgar	dc59ad5c80feda252f1b475399b56a5d01989e13
2432	1	tsosu	ˈʦosu	adj	whole; entire	2	f	vulgar	b34eeb2177d99b4abfe8e47c8e88c573be628171
2433	1	tsoswows	ˈʦoswows	n	integrity	1	f	vulgar	cd96a0c24a027157cee0e4020bd099cd0858d88c
2434	1	tsote	ˈʦote	v	flow; leak	2	f	vulgar	9ab42e709fe259dcfd3a2d17b985cc78da845671
2435	1	tsotn	ʦotn	n	lizard	1	f	vulgar	92a02bf97eae15c5b94f9917aaaa79d8db9ce0ed
2436	1	tsots	ʦoʦ	v	face	1	f	vulgar	cca0d7ed64efce57d2bbf5b6baaa584d39375241
2437	1	tsowko	ˈʦowko	n	cathedral; temple	2	f	vulgar	88d97ec40dfc6a033a5b5fa6a64d462c53b7843c
2438	1	tsowkuls	ˈʦowkuls	v	keep (store); store	2	f	vulgar	940a08c0967f648cd9b302748463f01cf1920954
2439	1	tsows	ʦows	n	brother	1	f	vulgar	d9635f5b470f49eb83d243ee3973e4cae8bc0233
2440	1	tsowso	ˈʦowso	n	shore; coast	2	f	vulgar	89010d31f66ebe61294d0f30336d04064521ae58
2441	1	tsowso khotn	ˈʦowso xotn	n	beach	1	t	vulgar	08ce37d5b93c29ee665f15b9e35f5018d5066645
2442	1	tsoyl	ʦojl	v	import	1	f	vulgar	9c9e835662b1a5da7aae93d3580da18f22e1686b
2443	1	tsu	ʦu	v	show; demonstrate	2	f	vulgar	1eebd2b4c8d1a9a694bded3c3abc4a4329868c90
2444	1	tsub	ʦub	n	hand; palm (of hand)	2	f	vulgar	e1cab1cc8593d50cc0401352f4c1fc3dcd1aa5bc
2445	1	tsuble	ˈʦuble	n	valve	1	f	vulgar	2bf3fc3fd010c7aef6b9f24dd9c3dff7f49a943d
2446	1	tsubsu	ˈʦubsu	adj	humble; modest; shy	3	f	vulgar	72f68c3b04bc381d59e3121cc9ef245596110592
2447	1	tsud	ʦud	v	convert	1	f	vulgar	1e3458aa3a8d947eaa99e25c5e02f52dc4c4e31e
2448	1	tsudolchi	ʦuˈdolʧi	n	eel	1	f	vulgar	2ab26bc936f3839b95c1a218b6346affd8eb9149
2449	1	tsug	ʦug	v	call (cry out)	1	f	vulgar	4dd2e4da53b6021bb497126863ee8928776b0aed
2450	1	tsugch	ʦugʧ	n	lion	1	f	vulgar	ffc54863cdcc24032700b81993dda652c811fd65
2451	1	tsuhbi	ˈʦuhbi	n	spy	1	f	vulgar	3dec120896d8427734dd75d78a824f0c38f5e9a1
2452	1	tsuhwo	ˈʦuhwo	v	print	1	f	vulgar	993114e52a648d2478367986854857eac296be20
2453	1	tsuhwo ned	ˈʦuhwo ned	n	fingerprint	1	t	vulgar	21cc19b82132aa4e4e72e3e63ebb47eca684f6a6
2454	1	tsuk	ʦuk	n	rule (law; regulation); condition (requirement; stipulation)	2	f	vulgar	4540d0b07a18ab7939fa1ffd054c25048b54d281
2455	1	tsukh	ʦux	v	smuggle	1	f	vulgar	a4194b8c77d905e23c346c59bed30fe02ff9c528
2456	1	tsukha	ˈʦuxa	n	counsel	1	f	vulgar	69bdde5899a0873630d32899b1d45915a7806e20
2457	1	tsull	ʦull	n	button (fastener for clothing)	1	f	vulgar	814889820beb67ba49cb32aa6bee560651cda540
2458	1	tsulp	ʦulp	adj	wrong	1	f	vulgar	18071cdc850a500b34431d9eb4a237819bfe6ed4
2459	1	tsulpu	ˈʦulpu	n	sin	1	f	vulgar	20d5540400d69b0a133b92211c5d909fef499c62
2460	1	tsuls	ʦuls	v	discuss	1	f	vulgar	f4190ac78da82db85ef4e81a173d976bf8931173
2461	1	tsult	ʦult	v	crumple; ruffle	2	f	vulgar	bc3b0bf514c2b9d0efc8ef64a4c3516b0b0cfdbd
2462	1	tsultsak	ˈʦulʦak	adj	gradual	1	f	vulgar	672a6d0ef97d64abcafdaf7225345ce836a020a5
2463	1	tsumb	ʦuᵐb	v	consolidate	1	f	vulgar	eb50a7975f65a7353a4be6cc0089d84d0b47dfd9
2464	1	tsung	ʦuᵑg	adj	powerful	1	f	vulgar	2f9576e338688dc9c472cac78b7e626e04ffb80e
2465	1	tsunga	ˈʦunga	n	underwear	1	f	vulgar	c9c16fe6d4eed9ced568dbaa35da893741627834
2466	1	tsuns	ʦuns	v	cook (prepare food)	1	f	vulgar	be03a2d66dcd9bea68788d6b84ac8641879793ea
2467	1	tsunw	ʦunw	prep	before	1	f	vulgar	9f5815c214746fd8db8e390ec7c4e873f3e2d89e
2468	1	tsupna	ˈʦupna	n	cabbage	1	f	vulgar	9017ee3c7b8b3a0a40539c80c78bf5886ebc5461
2469	1	tsupyi	ˈʦupji	n	ornament	1	f	vulgar	c6a57eff37e9bfba938b798734d64e8669171aff
2470	1	tsus	ʦus	n	west	1	f	vulgar	54a80a8f0dafeec07f76943e91789c19d4565bce
2471	1	tsusi	ˈʦusi	v	kill; murder; execute; destroy	4	f	vulgar	735b5e36a4fca2aed978e8a367220b78542c1276
2472	1	tsusilch	ˈʦusilʧ	n	killer	1	t	vulgar	e2abfe3570fcaf22af9d1068dcb6905a72736654
2473	1	tsust	ʦust	v	commute	1	f	vulgar	cea9d6a818fc8ae33228dd4416bb30525812dbbc
2474	1	tsuswad	ˈʦuswad	n	funeral	1	f	vulgar	28cc433534224f052ad48df791410d24e279eb1c
2475	1	tsutdunw	ˈʦutdunw	v	measure; calculate	2	f	vulgar	0b49a3e7e21be86bf6647341534806c45daa4b18
2476	1	tsutgo	ˈʦutgo	v	cover up	1	f	vulgar	05af862735680412c6756aa8447e3ce97c3b6105
2477	1	tsuygui	ʦujˈgui	n	owl	1	f	vulgar	d10b63a867a2565f87effe579ac61887f947df1a
2478	1	tsuyo	ˈʦujo	n	paint	1	f	vulgar	b3f24a0e79ce9652e872099ee8cc9861202bdfa9
2479	1	tsuyolch	ˈʦujolʧ	n	painter	1	t	vulgar	d9f77efc89e71a09670a6c708f0a50118e934b85
2480	1	tsuyt	ʦujt	n	herb; flower	2	f	vulgar	7109160e212c4b146207ced209f46b6ed11eee75
2481	1	tsuytu	ˈʦujtu	n	toy	1	f	vulgar	a675283c98afbf12fd7ea55167332b52711b72ab
2482	1	u	u	v	be (permanent state); be (temporary state)	2	f	vulgar	e7fae8ee505baaf9d173a47ea7f42763862c2577
2483	1	ubaynekh	uˈbajnex	n	scene	1	f	vulgar	d05535f82893a25cb6c69ef57d4d2e476812d232
2484	1	uble	ˈuble	n	mosquito	1	f	vulgar	37429c3db9eae3f1f593b1d44c27b1edf8136731
2486	1	uchnoimb	uʧˈnoiᵐb	n	neighbor	1	f	vulgar	4d3aca4fbe2d285582d80994d5b81750befc5a0b
2487	1	uchte	ˈuʧte	n	song	1	f	vulgar	fc83a958207359577cb3d3d5b5773fa68ad33e6d
2488	1	uchtelch	ˈuʧtelʧ	n	singer	1	t	vulgar	a9513c31f0f512778aa3886e0da018b1d5761a76
2489	1	uchteots	uʧˈteoʦ	v	sing	1	t	vulgar	c40f856969f927eb39cc9f45c491368efa2fbd0a
2490	1	udn	udn	v	lend; loan; invest	3	f	vulgar	2ad1b99325e013a92b7b692850796a076cbad712
2491	1	udyi	ˈudji	n	chorus	1	f	vulgar	ee9980918078a872e7d5c64615cfb97f6ef8b813
2492	1	ug	ug	det	enough	1	f	vulgar	5c1c832f8a6412d51656c213a6c6091d7363051e
2493	1	uga	ˈuga	n	liberty	1	f	vulgar	feb596fcf16af6e9d735354ec16b7e71bb2c427a
2494	1	ughaws	ˈughaws	v	absorb	1	f	vulgar	bdf993d70794f8e20698ea96750ba3fa68d5628c
2495	1	ughotte	ugˈhotte	n	tree; wood	2	f	vulgar	21909234b9e97c3cfc662cb96d8f4e8ac01a530c
2496	1	ugyotn	ˈugjotn	adj	aroused (sexually)	1	f	vulgar	a4cce45dfb2fab108e555c4905f3b16bdd8183cf
2497	1	uhets	ˈuheʦ	v	heal	1	f	vulgar	eb571aff2ab507bdce6cdc9fa5459cc6db077974
2498	1	uhil	ˈuhil	n	lesson; lecture	2	f	vulgar	8e5a638d729c5f17a0b41c75882ddd1d3a20a27d
2499	1	uhkogch	ˈuhkogʧ	n	meeting	1	f	vulgar	5e806f29422c6674b5f1c163fcc79943973734c7
2500	1	uhkogchots	uhˈkogʧoʦ	v	meet	1	t	vulgar	c4dca0a118fb314c3318d0a7bd1637b745a195bc
2501	1	uhla	ˈuhla	v	exclude	1	f	vulgar	5c5c7ef7d787551c5d303f1d1da5efd952443c53
2502	1	uhlolb	ˈuhlolb	n	friction	1	f	vulgar	74c6eef0b8c95925d2ee2bd422442019eb253129
2503	1	uhwo	ˈuhwo	v	qualify	1	f	vulgar	f64fc1de58a014c5721aebe0b9e19fa1d983d1cf
2504	1	ui	ˈui	n	security	1	f	vulgar	db08d9219f6e3e79575755c4e42591cab0db54c2
2505	1	uk	uk	prep	inside	1	f	vulgar	5941fdf05121839f22f3aaa306ff79958a783aaf
2506	1	ukhgi	ˈuxgi	v	cruise	1	f	vulgar	1b06b44e11637eda576cae8837bb5728a0e99351
2507	1	ukhgo	ˈuxgo	n	clue	1	f	vulgar	f9a5f3c16e8fc4c2cee73f4869697b3b30337b68
2508	1	ukhsinkh	ˈuxsinx	n	basil	1	f	vulgar	b83a4add00918b1d6b34139cbc2f0ea53183d14c
2509	1	uknok	ˈuknok	n	coffee	1	f	vulgar	ead9d442860f959af8cc65e237df2a988c8af3ba
2510	1	ul	ul	n	mission	1	f	vulgar	edfa2b06ba62aaeb9d789b51f7efdd47b0e7508c
2511	1	ulch	ulʧ	n	crime; felony	2	f	vulgar	6c8e64befdc38e493bc70c3ff1a14d6b2ed18cf3
2512	1	ulchulch	ˈulʧulʧ	n	criminal	1	t	vulgar	df2e0727a0a249810f56a788c008321d097d6236
2513	1	uld	uld	n	jam	1	f	vulgar	74556d0d412f3f33c02b360d9643632ab92fd0bb
2514	1	ull	ull	conj	whether	1	f	vulgar	a65de778380c8b5de19a9334acdb7e5ca3b13073
2515	1	ulp	ulp	n	whisker	1	f	vulgar	8da02bfe4de3d92d75728b000355b38d69c92b74
2516	1	uls	uls	n	condition (requirement; stipulation)	1	f	vulgar	5102fcbbb0e83d537dd5d48a02aac2f1e90e9324
2517	1	ult	ult	n	canoe	1	f	vulgar	c42b421d987138f93fc789965307cd4d8da527c2
2518	1	ults	ulʦ	v	spray	1	f	vulgar	3666c4173d6cd4313e95b6298643e93a8c8037c0
2519	1	umb	uᵐb	v	finish; complete	2	f	vulgar	c116665964faa97fb827fa1521bdfc10f2a87565
2520	1	umb	uᵐb	n	end	1	t	vulgar	8125ab8d4b69f25fd36d068b61c9732b7ae9bf25
2521	1	umbilp	ˈuᵐbilp	adj	final	1	t	vulgar	e600cece268427e1222b7d097d34564f22a8a58d
2522	1	umbilpisk	uˈᵐbilpisk	adv	finally	1	t	vulgar	1a2ae50805513c282f99fd44a91a0114e6e429db
2523	1	umbo	ˈuᵐbo	adj	awake; aware; conscious	3	f	vulgar	f4d89444a0d26f3e1bce8595df9e3549677fe0e8
2524	1	unbe	ˈunbe	adj	classic	1	f	vulgar	f466d0c85cc9894ec367580ae69f42a0f01151bd
2525	1	unbu	ˈunbu	n	case; event (occurrence); incident	3	f	vulgar	16a9f636cb430df8c0c3ee262cf5fb35e37e8dc7
2526	1	ung	uᵑg	v	pour	1	f	vulgar	eed019ef542c7c5bb05907f80c20e041245e495c
2527	1	unhe	ˈunhe	n	genetics	1	f	vulgar	40a1484e890a1a9c7d89cd791705b3b595277c90
2528	1	unkh	unx	n	potion; elixir	2	f	vulgar	c9d36d8c313a44baffce23da51562372be2e34e2
2529	1	unw	unw	v	protest; resist; complain	3	f	vulgar	da904cbe7a575100bb2ca102288fce3a2f7e40ba
2530	1	unwa	ˈunwa	n	allergy	1	f	vulgar	aaa215958c546f94f012b502f705be8b18504acf
2531	1	uomb	ˈuoᵐb	v	dial	1	f	vulgar	b39962665ceef497ab0e2017e310a196dcf215b3
2532	1	upwa	ˈupwa	v	copy; imitate; replicate	3	f	vulgar	5682fdc54cedd4d8af20ba3358abb53085e8c1ef
2533	1	us	us	n	moss	1	f	vulgar	d8ba9bd1c13d677db3dab9f4f884914a5c744c73
2534	1	usahid	uˈsahid	v	monitor	1	f	vulgar	bf97b52a54dd061f29c8c6ae5f42cd5c013593c6
2535	1	ust	ust	v	recommend; advise; endorse	3	f	vulgar	c098283d954dca0d234ee2621eb85cdb39a60d97
2536	1	utbe	ˈutbe	n	weight; leverage	2	f	vulgar	74f1eb5187b11b533285879738d77dc4edb9fda4
2537	1	utbeots	utˈbeoʦ	v	weigh	1	t	vulgar	06c024afc5373b792bc9bf8a06799987d134f6a0
2538	1	utgo	ˈutgo	v	display; advertise; reveal	3	f	vulgar	62ee72028de12dc8e99c1319479c5284a8d21636
2539	1	utgulb	ˈutgulb	n	family (children and parents); family (related by blood)	2	f	vulgar	1e2d4e24d45937be0f01e5dcf40c188c873ff984
2540	1	utiwens	uˈtiwens	n	inn; lodge	2	f	vulgar	8add4e0e5f1603bef27af4128cd8e7ba54900557
2541	1	utkik	ˈutkik	v	restrain	1	f	vulgar	f43ebd02c5106a5352eb1edd15d5b6e49a9e0260
2542	1	uts	uʦ	n	wedge	1	f	vulgar	eefac62425e34d1debc9b5974ce7244df284abed
2543	1	uttach	ˈuttaʧ	n	bath	1	f	vulgar	0ddf26574944169816a13a2af0f5bf73c44cb01b
2544	1	utte	ˈutte	n	neck; collar	2	f	vulgar	3c64ff433d061bb3927b7baee9ea5dffb06960c8
2545	1	uygipni	ujˈgipni	n	signal; alarm; siren	3	f	vulgar	02d6a19b8480747e5c0de5bf4dc260631ad5a98a
2546	1	uyk	ujk	n	trumpet	1	f	vulgar	588b904c657be2e4bed660300d80261e31ea7d94
2547	1	uyti	ˈujti	n	alibi	1	f	vulgar	325225e176b648e33437eceea611d4ccc252a3b9
2548	1	wa	wa	v	be (exist)	1	f	vulgar	6fc98383a4cc56a5e7a5fac46b8b921990301da4
2549	1	wab	wab	n	lunch	1	f	vulgar	b923223efa8bce1582e912aa4d78590fc3dbcf6e
2550	1	wachi	ˈwaʧi	n	span	1	f	vulgar	301f205f752191354a87e6c5915073701f341b74
2551	1	wachni	ˈwaʧni	n	bitch	1	f	vulgar	f1885d939ae930124f7dc089b6fd1a604c6336d9
2552	1	wachoiws	waˈʧoiws	n	article (text)	1	f	vulgar	d3a51546daa3c03c3000e0b3d8273cb95d2af394
2553	1	wad	wad	n	face; forehead; brow; front; character; persona; facade; surface	8	f	vulgar	3fea2039a93534783a03ba217c368c37d74739b8
2554	1	wadn	wadn	n	prestige	1	f	vulgar	a16cca34bfa760bc37f26adc65e46bb773716af4
2555	1	wag	wag	n	oven	1	f	vulgar	663187af24ba5eaba3ce03571b45b10d9810c44c
2556	1	wagya	ˈwagja	n	edge; verge	2	f	vulgar	9981a378988bc66b3a031193b4286f0dfd3e6946
2557	1	wahlals	ˈwahlals	n	nucleus	1	f	vulgar	9b2a067ce5c339164c0dbf3f5722ea8ee4dadf41
2558	1	wakho	ˈwaxo	adv	more	1	f	vulgar	bc6b8d6bc8ec35b67c1f758e3f54988c24801fcb
2559	1	wal	wal	n	air; gas; atmosphere; breeze; weather	5	f	vulgar	20859f7d7bba447166ba815b6f3f20762c9af1c0
2560	1	walli	ˈwalli	v	miss (long for)	1	f	vulgar	5d25e376e50b3c53ba71ce22bc808a79b4c79caa
2561	1	walp	walp	n	cow	1	f	vulgar	090b9e23b58ac21ba067b3ef3b218e25b4ebb1c7
2562	1	wals	wals	n	nurse	1	f	vulgar	f778e319db1eeece30a9aa9dccf1048318593415
2563	1	walt	walt	v	date; go out; escort	3	f	vulgar	709a75018940facb6dd4cfe0bd2cf18a9f8541b9
2564	1	walts	walʦ	n	compassion; empathy	2	f	vulgar	c345453d1a3380e13f4c858ccc3cc8f11471a00f
2565	1	wamb	waᵐb	n	train	1	f	vulgar	215ea6f91f1e4a7285a747a49c1971af6e830e63
2566	1	wamb	waᵐb	pron	you	1	f	vulgar	549becc9f1f8a7d6ed06c9366e84dd60f19a4873
2567	1	wande	ˈwaⁿde	n	stable	1	f	vulgar	b0ef0c9badcc6ae2ba7243c157a03fd8df0f00a9
2568	1	wanekh	ˈwanex	n	mattress; cushion	2	f	vulgar	1afacf9cf470ee41e8380bc8e057e8af7dd5f1cb
2569	1	wang	waᵑg	pron	everything	1	f	vulgar	d5bd7dc5df3762d5152b5453266acf338b45b037
2570	1	wans	wans	n	hawk	1	f	vulgar	32ebacc33d60b890b938d067e9f8c04bdd975058
2571	1	wanw	wanw	adj	bankrupt; broke	2	f	vulgar	a0d3287e195224fe6a50ee301bd3b1270d4f0541
2572	1	wapyolch	ˈwapjolʧ	adj	curious	1	f	vulgar	94ce9805d66037d186d847eb800652b88f7f6573
2573	1	was	was	n	nerve	1	f	vulgar	4d980b10d6c128f05ac447e27411492090844e74
2574	1	wask	wask	n	excitement	1	f	vulgar	9f255f3dd47a4bd08a15db3ac9f11f1798a1d7de
2575	1	waskots	ˈwaskoʦ	v	excite	1	t	vulgar	59bd78502dedc382aae63b6b277fa37b37e14107
2576	1	wasold	ˈwasold	v	fire (from job); discharge	2	f	vulgar	b9e32e36d896629e8f0936efa26ead7f60c43f68
2577	1	watki	ˈwatki	prep	throughout	1	f	vulgar	61608af30c37ae8c62a366d80b15781de5d3e718
2578	1	watkuka	watˈkuka	n	torso	1	f	vulgar	11e9e4ad0c258b1e129cce8574ab7f55e337cb65
2579	1	watslemb	ˈwaʦleᵐb	n	wave (ocean); surge	2	f	vulgar	800dca96b70485bd921a3c20a96263947cc1f450
2580	1	waws	waws	v	stare; glare	2	f	vulgar	7931fe9012fdbd72a892471fec5c975e2df32d55
2581	1	wawtond	ˈwawtoⁿd	n	army; military	2	f	vulgar	131560f91b64481862767ee82fe872e27f7dbff5
2582	1	wayk	wajk	num	trillion	1	f	vulgar	97c5b0cb45b9d347594fab356e3da1dbfe89bf36
2583	1	wayt	wajt	v	pick	1	f	vulgar	0a0180d4c9f7f136c06cf51d409dc592a3292167
2584	1	we	we	adv	most	1	f	vulgar	0f1b08dc437672b6a860294a55ffee4dd8747f51
2585	1	web	web	n	vase; urn	2	f	vulgar	01cab15062c98133f17fcb84ebf0476b6b664b58
2586	1	websibse	webˈsibse	v	wash; rinse	2	f	vulgar	dc131e5017adbd1154ed7862631b295ce0ed4b2a
2587	1	wech	weʧ	n	average	1	f	vulgar	2fdf61414ac9d8ecb2b14716bebb5410cc85aefb
2588	1	wed	wed	n	recession	1	f	vulgar	452f48091ece04dfa5199b25186f5a359ff30565
2589	1	wedn	wedn	n	quality	1	f	vulgar	d5cf93ba14ede660e381488e25c3e9fd342a30f0
2590	1	wedn gu	wedn gu	n	essence	1	t	vulgar	f5804eca6455df9585f2f9e2ef87aca87d8397d8
2591	1	wegu	ˈwegu	n	mathematics	1	f	vulgar	a1c4bc235b5af85ecf72f7e7193d2c6701c86237
2592	1	wehilts	ˈwehilʦ	v	snatch	1	f	vulgar	36ce1ff0d5a94a572c132c06dcf2d54c9fc7f112
2593	1	wek	wek	adj	right; correct; true; appropriate; honest; pure; sincere; clean; earnest	9	f	vulgar	88c241e66a875207ca1e8547ed1e84d81a3157fd
2594	1	wekhi	ˈwexi	v	imagine	1	f	vulgar	065264cf4d2c1d28aaf743c0e4a3c27ef887aca7
2595	1	wekhkas	ˈwexkas	v	divert; distract	2	f	vulgar	8dae4487f99d6e389b554e1716fd2eb02b03a8c8
2596	1	weksa	ˈweksa	n	seaweed	1	f	vulgar	b5cc6bafbb17a3b8eaad193db5d362331c915ef2
2597	1	well	well	n	bubble	1	f	vulgar	309a2006e2f3eeea188830578c25c7f9bfa99719
2598	1	welp	welp	n	oath	1	f	vulgar	690e36f874cb8d4bba2ea552361c21f74f46e4ef
2599	1	wels	wels	n	elk	1	f	vulgar	411189725be71d9e7a12599f76b5bcbfaedb3d8a
2600	1	wemb	weᵐb	n	silver; money; coin	3	f	vulgar	81666d5fb9ab06c57d3632a9b4b7a02ba1946564
2601	1	wend	weⁿd	v	break; shatter; smash; split; destroy; divide	6	f	vulgar	a51b0d50d0d363c68d4a8c28498d373bba5e270d
2602	1	wendeg	ˈwendeg	v	invite	1	f	vulgar	fca146d2cc4e7a85c12770963947301f079600b4
2603	1	wendilp	ˈweⁿdilp	adj	broken	1	t	vulgar	5234d9e82beadc331ed7b37d86c53d848393e5b4
2604	1	weno	ˈweno	n	pea	1	f	vulgar	5764f76cad332a2ed8055b07f82f3222f4da7570
2605	1	wepkehinw	wepˈkehinw	v	post	1	f	vulgar	5bd7f2ebb5ceb651527b38cdbe3f9426e2694952
2606	1	wepto	ˈwepto	n	cone	1	f	vulgar	ac6d75885c3e3734b1bfcdcee246f686c4ab3271
2607	1	wepyo	ˈwepjo	n	reservation	1	f	vulgar	893ef59464abc65779247e03c95e37766553536b
2608	1	wepyoots	weˈpjooʦ	v	reserve	1	t	vulgar	0bfba9ed1eeba3dd7592dc924b7b9a72454885dd
2609	1	weso	ˈweso	n	criteria	1	f	vulgar	b9070ba41e5dab351159aca2e9a2dc4cea1f25de
2610	1	wets	weʦ	n	bill; check	2	f	vulgar	ef4d5bcaad9ad9001876554a738fa54a1c03eed3
2611	1	wews	wews	n	victim	1	f	vulgar	6dda646fa8a0c55194dc40550ba30577b56a0345
2612	1	weyo	ˈwejo	pron	everybody	1	f	vulgar	88b4d713b32c99c1c85ca8eb1a3117abea579ef2
2613	1	wi	wi	adv	down	1	f	vulgar	aeb21078289bda7e940bd887231ff7c9a9b4db2e
2614	1	wi numb	wi nuᵐb	n	dusk	1	t	vulgar	967482452d3919866d4a0fd1a72be5cfd33be332
2615	1	wibond	ˈwiboⁿd	v	sway; convince	2	f	vulgar	2834cca93e10d671524014cee73c0f7eae57d789
2616	1	wide	ˈwide	n	peach	1	f	vulgar	e62dfee7a2ba710b667d22af203a92e7b6ce97c0
2617	1	widn	widn	n	door	1	f	vulgar	5c3e7223c4a48f26c0a9b55073bcb34deaa14b3f
2618	1	widuksu	wiˈduksu	n	gravel	1	f	vulgar	127883c33b4a218cf6b4b50825e3af8f0e11d1fd
2619	1	widyawpo	wiˈdjawpo	n	acid	1	f	vulgar	e238c7eb2aeb33ddd59e743dbc3a102f7b54c2af
2620	1	widyik	ˈwidjik	n	chasm	1	f	vulgar	6d978df8f54227cec19f4fad7ca3d8b39b9136d3
2621	1	wig	wig	v	row	1	f	vulgar	4d2ed4e886010cd9e3182fe1024ee44eefacbfda
2622	1	wigch	wigʧ	n	manner	1	f	vulgar	0d50132d92c6375cf61819b38c89835979d24f48
2623	1	wige	ˈwige	v	feign	1	f	vulgar	e29ad6c7357920f53966b73933be1612846902f2
2624	1	wihbubli	wihˈbubli	v	tear; rip	2	f	vulgar	b236b1e7a34bbebb3eae34616f3d45203711fe7a
2625	1	wihbusk	ˈwihbusk	v	pose	1	f	vulgar	54aa584fd22b8e07d4a623eb6100bd8eb9895368
2626	1	wihkobn	ˈwihkobn	n	tragedy	1	f	vulgar	7b1d176fb468c5503014b6f30e7b8bc76c4f0c95
2627	1	wik	wik	n	belief	1	f	vulgar	dbfbe6af13fe8804d81525ab6347d37680db3c9c
2628	1	wikh	wix	v	applaud; cheer; hail	3	f	vulgar	5ea37738b76ad9eb17afb6b377a03d2e0f8c3f4a
2629	1	wikha	ˈwixa	n	luxury	1	f	vulgar	edf4bdc0509877af6f1984354066e72cc842b8c4
2630	1	wikhits	ˈwixiʦ	n	pocket	1	f	vulgar	0752c924ad57b06fa5e3101193fbbd2dc18138a4
2631	1	wikots	ˈwikoʦ	v	believe	1	t	vulgar	836e8c1b527c5a308af458c600779834342993ed
2632	1	wilb	wilb	det	no	1	f	vulgar	86aeb2aa46da14600d5c9291d77ce3d342eef68d
2633	1	wilch	wilʧ	v	discharge; excuse	2	f	vulgar	2d526111f96fb5d5e7693ad2d9ca683aadc84c03
2634	1	wilhe	ˈwilhe	n	master; boss	2	f	vulgar	8c30afe276f8bb4515a66c8caff630d8f0aab0ec
2635	1	wilkh	wilx	v	breed	1	f	vulgar	4d6765c08c5b7bc399b295c88354ff8233df8921
2636	1	will	will	v	supervise	1	f	vulgar	3b022be9505d0ee0546d06108f11ed3f694c45c7
2637	1	willu	ˈwillu	n	gang	1	f	vulgar	088e8fc94749b16fa1600cc4c33eee9699fa37b3
2638	1	wilp	wilp	n	channel (of water); artery	2	f	vulgar	aefde9f86b61aa91d0df8b71a4444dc12ad303b5
2639	1	wils	wils	v	listen	1	f	vulgar	c0067b348b85fe2df03a313b2f9fb35a760d2228
2640	1	wilt	wilt	n	robe; gown	2	f	vulgar	5f18d72125cb19f89bb451cbb8d263a9c05176b1
2641	1	wilts	wilʦ	n	education	1	f	vulgar	85d7e5daac4cdf4cd79dcb4f5db38a8a76b6adcb
2642	1	wimb	wiᵐb	interj	well	1	f	vulgar	a4fba149a0caf7dba79e2cd82bb96f27ffdb1db6
2643	1	winbe	ˈwinbe	adj	subtle; elusive	2	f	vulgar	baf4ec34f4a34eb887e21879f97e18babd15df4d
2644	1	wind	wiⁿd	n	jewel; gem	2	f	vulgar	8759add9d697d3aebd8ec54415a179f790bdc484
2645	1	windi	ˈwindi	n	file; folder; record (written account)	3	f	vulgar	644cd6bd54bb6a0d2285254d20eb5bb290db8d9e
2646	1	wing	wiᵑg	n	candidate	1	f	vulgar	0f5db20641711db0f1685139817e3953ebf9897c
2647	1	winholb	ˈwinholb	v	gather; assemble; accumulate	3	f	vulgar	69a304546b019d217d7e692e26f6bfd47492d82e
2648	1	winkh	winx	v	doubt	1	f	vulgar	400886fe4f29d2387c47664298aa938343022dec
2649	1	winpe	ˈwinpe	n	nostril	1	f	vulgar	a3f27c19f14aa848122b084825764e715eb69607
2650	1	wins	wins	adj	native	1	f	vulgar	9543143d5f26750cc69b6e4fea87ba484f04a7e0
2651	1	winu	ˈwinu	n	blur	1	f	vulgar	486052740181f175f51f3cf519917da234c50e69
2652	1	wiping	ˈwipiᵑg	v	stun	1	f	vulgar	a625b1b9cb538b1a838e893ff20879884ec44a2d
2653	1	wipwus	ˈwipwus	v	transcend	1	f	vulgar	c20736333f9f24f76474e9b0367909df2e817448
2654	1	wis	wis	adj	dark	1	f	vulgar	fc5bda47371979eb3acca69e12bba3767e5269d0
2655	1	wisk	wisk	v	bless	1	f	vulgar	118e39f52a440c7133b380325ead6626649b0b4a
2656	1	wist	wist	v	smell (emit odor); stink	2	f	vulgar	95c27c939464c80b3aa0741a12c87e1b7dcb61d5
2657	1	wiswe	ˈwiswe	v	withdraw; take out	2	f	vulgar	a8675ed70a0a1a3b8d220a06dc741e221691b178
2658	1	witchi	ˈwitʧi	adj	fuzzy	1	f	vulgar	9caca74570475fb3798170c9a19154aa473a276a
2659	1	witdihi	witˈdihi	n	wallet	1	f	vulgar	f6bafb79730aa00b3ba1a529924ea064a6302c9b
2660	1	witkhi	ˈwitxi	n	tab	1	f	vulgar	4758d7e96b4d99743f0a6dc58a2b3e73b519675f
2661	1	witn	witn	v	kiss	1	f	vulgar	dc5156aeb67b1a2595fdbf504f26009d89102a82
2662	1	witsung	ˈwiʦuᵑg	n	confidence	1	f	vulgar	3b82a231a7618426472f04c10bba53bacf51ddc0
2663	1	witu	ˈwitu	adj	empty; naked; nude	3	f	vulgar	4dc9a9b9d5727b55d154f0d1ac1d263673e57b55
2664	1	wityi	ˈwitji	n	cleavage	1	f	vulgar	315add76e46d554c0d0be02110783ec981da9595
2665	1	wiws	wiws	prep	onto	1	f	vulgar	17988d8a6f0d7c722e9088535828a5d4bed13ece
2666	1	wiwts	wiwʦ	adj	fancy	1	f	vulgar	fb86d2f5c5aceaa5551c7feee66283580b59de70
2667	1	wo	wo	v	go; leave (depart)	2	f	vulgar	58189ea5ec6ea5b3bfe848f15bdaa1c05f7cd0a3
2668	1	wob	wob	v	fly	1	f	vulgar	1c9f2085407315880ca146d8ee20c760ec8fa13b
2669	1	woch	woʧ	n	fort	1	f	vulgar	8349c031ced689a75a8306b978992d758a3cd33f
2670	1	wod	wod	n	spring (season)	1	f	vulgar	8f31e794fa5634d9dba500698299187c9ac00678
2671	1	wodyetko	woˈdjetko	v	investigate; inspect; interrogate; probe	4	f	vulgar	54f9424263e5a86bed43520b3d52ba99dd6956f5
2672	1	wog	wog	n	usher	1	f	vulgar	ba046dea55706e5b234118ed31102131624f2ac0
2673	1	wogch	wogʧ	v	owe	1	f	vulgar	38f2b236c61278529fc4330f0c592b110817abdf
2674	1	wohek	ˈwohek	adj	handsome	1	f	vulgar	c58d2189ae29940517cf5876b2006ccae3dc8b34
2675	1	wohwoi	woˈhwoi	n	heel	1	f	vulgar	4c06a6bc600dee3f508c22644c33b5bc3c32c537
2676	1	wok	wok	n	bottom (lowest part); buttocks	2	f	vulgar	452009ebf75d70b11fd1d9ea04eaff9780ba8f53
2677	1	wokeda	woˈkeda	v	hop	1	f	vulgar	3e02e5adfe30f0e67bf073b6dc38babdd8409bcf
2678	1	wokhi	ˈwoxi	prep	after	1	f	vulgar	c816ebaa72b4a3a6cad86f2fcc6e84f0afae1874
2679	1	woktsi	ˈwokʦi	n	tenant	1	f	vulgar	df4edff36fed2f943c3280ce93bf3d9cd2f2b2e2
2680	1	woktso	ˈwokʦo	adj	left	1	f	vulgar	8850d4e771dedb98d1838b9e54403256c3d028a3
2681	1	wolch	wolʧ	n	scope; extent	2	f	vulgar	90fb4baafc58ad5795e9c1229bc3ccea8fc1a7be
2682	1	wolidn	ˈwolidn	n	drought	1	f	vulgar	0026f29f1535c43d6806cdc2d8ecef8ad0e5dd2a
2683	1	wolp	wolp	adj	only	1	f	vulgar	cf686304f544a479c614291e353318dec210ecd5
2684	1	wolt	wolt	n	evening	1	f	vulgar	f18c951f58502e904c732b2a37d715d184278560
2685	1	wolts	wolʦ	v	support; brace; justify; advocate; reinforce	5	f	vulgar	89d49dbae61c3b0ff2b088f1899c69d49f806235
2686	1	wolts	wolʦ	n	support	1	t	vulgar	a21b403aa0c973e79fab8ec3b31dbd77c3638a64
2687	1	wong	woᵑg	n	rice; grain	2	f	vulgar	5fdac3107c9efbc9d2861ba0a6c96bccddaf5a4d
2688	1	wongins	ˈwongins	v	stoke	1	f	vulgar	f9a46e88bd25beb81614a6fdc5b8f738dd54ac56
2689	1	wongo	ˈwoᵑgo	n	lottery	1	f	vulgar	88af97ad1c7dbfff07d0790d31acd87e7eea551f
2690	1	wonw	wonw	n	liver	1	f	vulgar	15b63e864560ac84b8a6f30755aee9e1f451fd6c
2691	1	wopu	ˈwopu	n	meal; feast; festival; picnic	4	f	vulgar	a2321e119a91c6e77fdc28c7192c261572e560cb
2692	1	wopuk	ˈwopuk	n	restaurant	1	t	vulgar	db08db61c5669e8f0a26d368c669183ef468b99a
2693	1	wopyi	ˈwopji	n	storm; hurricane; turmoil	3	f	vulgar	187b21573eb94c76735529e46e3ea37a3e9a936b
2694	1	wos	wos	n	information; data	2	f	vulgar	050c1e0c4ed66f1880b032ecc322afc77de6c9e8
2695	1	wosk	wosk	n	soul	1	f	vulgar	c0a6797b8de46597f17fa082d003c7fd35edee72
2696	1	wost	wost	n	bug; insect	2	f	vulgar	77f57fa4e908ebdf352a3c616caecc7629d1c27b
2697	1	wota	ˈwota	v	curse	1	f	vulgar	9b60b86ff0cab5d6387e42021c14a622682287f7
2698	1	wotda	ˈwotda	n	stalemate	1	f	vulgar	2c6a55d38fbfe1f6d747cc97b637d6ac25c3e1da
2699	1	wotkhu	ˈwotxu	n	contact	1	f	vulgar	bbeff565e38cdd92fe8182bbb3f074ad5b16933f
2700	1	wotnayk	ˈwotnajk	n	bait	1	f	vulgar	dc26407616b9c0563e1b629ceddea341aa6fc2e4
2701	1	wots	woʦ	adj	gray	1	f	vulgar	66ec75136afc10850c8753e0d0ff128e2fbbc5eb
2702	1	wows	wows	n	ambassador	1	f	vulgar	0e58c2c50a9570f94b043437626deb0e394b6129
2703	1	wowts	wowʦ	n	burger	1	f	vulgar	ea6eb1d945cb9f3cceaf026232e096f0f43a6133
2704	1	woyind	ˈwojiⁿd	v	spit	1	f	vulgar	4150078fa3c5eecad9f59aa1a182aa45cb4f08da
2705	1	woyl	wojl	n	net	1	f	vulgar	1b13ebfc8784bb8be167e702ea630c864a0f8315
2706	1	woyle	ˈwojle	adv	away	1	f	vulgar	d6f169a3fd64c4529ffc3aeeb041fef06883c6fe
2707	1	woyt	wojt	n	gene	1	f	vulgar	a66408fb2e38e6654b25fb2d8c1459bf2fc7422f
2708	1	woyta	ˈwojta	n	pearl	1	f	vulgar	e41e05f4555dbdb45013b8fb15f67b81f2648db2
2709	1	wu	wu	num	hundred	1	f	vulgar	e5ea2712858df3d558aa9e0c8fcef440f8351b64
2710	1	wu	wu	pron	he; it (m.)	2	f	vulgar	d92df0fae5d59a23b522fb833028f911d7738809
2711	1	wub	wub	n	pastry	1	f	vulgar	091fe7f895cb24459c07e6e8e620cef57072c4a8
2712	1	wudyikh	ˈwudjix	n	melody; tune	2	f	vulgar	37ed0980113457bb3d9fafe40765c726cd9f0eb3
2713	1	wug	wug	v	hide; protect	2	f	vulgar	ff6a922433112c2b15856360333b4b38ee572464
2714	1	wuga	ˈwuga	n	maid	1	f	vulgar	6941582300a862249423a5532c883cee3fd57047
2715	1	wugya	ˈwugja	n	phrase	1	f	vulgar	5d2f3457d3ec9a2b7ee6495c28be2c27cb2dcd93
2716	1	wugye	ˈwugje	v	insist	1	f	vulgar	e1abeacc11a60e0af8ab65fd78b001b45146c674
2717	1	wuhus	ˈwuhus	n	grill; barbecue	2	f	vulgar	2afe6530d0935b93ef895cf084584fb7610fe638
2718	1	wui	ˈwui	n	party	1	f	vulgar	400426ea34352df59ce17152521f095cdfaafd42
2719	1	wuk	wuk	n	soil	1	f	vulgar	c3cadef434a5f5636c8f02d7342c1a68d0567aa7
2720	1	wukhi	ˈwukhi	n	dairy	1	f	vulgar	72729e26faf516aaeacd6e6489f3226ad673e290
2721	1	wul	wul	n	smoke; cloud; dust	3	f	vulgar	b3a946c4746ea048eb9a5998524f3a47d81653b5
2722	1	wuld	wuld	adj	temporary; brief	2	f	vulgar	1f27a383dccff0483b3fbf61a373b1965ed4b331
2723	1	wull	wull	n	dirt; pornography	2	f	vulgar	75bae18d331866bc60f7d0e80f30db1731535d83
2724	1	wuls	wuls	conj	while	1	f	vulgar	8f04659d144f019f7f9c04f26738433386dd7340
2725	1	wult	wult	n	parlor; salon	2	f	vulgar	5997633180d1bfd0730421fffca0d0926a865a55
2726	1	wundo	ˈwuⁿdo	n	talent	1	f	vulgar	94252efa8c5d7751a1f33a074796214792642f85
2727	1	wungo	ˈwuᵑgo	n	worm	1	f	vulgar	164ea94f49ffd4fc08768bbac8cd712f820920df
2728	1	wuniwpes	wuˈniwpes	n	female	1	f	vulgar	bb77acf6ef811cc1c7d91b9e7cf7937128a711f2
2729	1	wuns	wuns	adj	extinct	1	f	vulgar	c7f7106f0b3063b133f5232c66a8342dcc729fbf
2730	1	wunw	wunw	n	packet	1	f	vulgar	d2005ecb4be0dafb995b6eda2ca0c5c93c63f1e9
2731	1	wupkhesk	ˈwupxesk	n	mold	1	f	vulgar	2680bee67bb461b97cbe0023ca45ba2a307718e1
2732	1	wus	wus	n	diner	1	f	vulgar	80987a7600d942c6d858acfe3b49b6d0813abbe2
2733	1	wusk	wusk	n	stay	1	f	vulgar	8c3bd06fbaf268ab25eed53f1c601ad1be7c3b3c
2734	1	wust	wust	v	extinguish; put out	2	f	vulgar	a38157bee93d6ba22067d00ace31248874e780d1
2735	1	wutn	wutn	n	luggage; baggage	2	f	vulgar	12c7753b80a489a326fba607d99d260e518dadfc
2736	1	wuto	ˈwuto	n	sermon	1	f	vulgar	994b69e23796d7251077f6696704f373c244bfda
2737	1	wuts	wuʦ	adj	automatic	1	f	vulgar	94a180542967fc0a41833744315b30035d24eda0
2738	1	wuyk	wujk	adv	off	1	f	vulgar	cade4922c77781766083c3d128e3ae9d6b489d31
2739	1	wuyt	wujt	v	ban; prohibit; restrict; veto	4	f	vulgar	5e7bcfe1441cf28f83c4de22204af6c780eee174
2740	1	ya	ja	det	what	1	f	vulgar	d266fbe88f03ed18dbdff1db7d7d401349b9222a
2741	1	ya	ja	pron	what	1	t	vulgar	7e24d8f357a866bce96891a42bd6fff4bb856837
2742	1	yab	jab	v	melt; dissolve	2	f	vulgar	ac45256da4e425c328f42f5607e101fe38ce71a4
2743	1	yabn	jabn	n	south	1	f	vulgar	db5172f266fdfcb364f51d52195639615c554ffe
2744	1	yabu	ˈjabu	n	current; wave (ocean)	2	f	vulgar	c7f5e272c0140f71dc16930a563a72050973fbe2
2745	1	yach	jaʧ	v	abandon; desert; evacuate	3	f	vulgar	3a75b9d24100e5a8878f9c603f01d516f3cef24f
2746	1	yadn	jadn	n	tent; camp	2	f	vulgar	51f1ae5d82d1d9a6bb5020a0c78273fb4e0d9677
2747	1	yagch	jagʧ	n	spear; lance; pike	3	f	vulgar	63f1f999036b15f21b7f0db822e49195a2fc8fb2
2748	1	yaha	ˈjaha	n	discourse	1	f	vulgar	04620e2449d566808a0fa3b5d87040b142a22bd6
2749	1	yahilhu	jaˈhilhu	n	spa (mineral spring)	1	f	vulgar	c5da3e4cb474c69aac683de7f520a8e91ef8478e
2750	1	yahist	ˈjahist	n	shell	1	f	vulgar	0b26bdfc6051670918f1eab6db6944c76ecb7961
2751	1	yahos	ˈjahos	v	review; analyze	2	f	vulgar	fa5370f961849155dc4f9631e170a80672d837fe
2752	1	yak	jak	adv	always; all the time; forever	3	f	vulgar	d2a32b454c429265fe3fff1ebeb8bcf2a57d38f9
2753	1	yakh	jax	v	fry; simmer	2	f	vulgar	80361ace132eda6dd7d2b057e8c8d371b2749ffd
2754	1	yakhna	ˈjaxna	n	ink	1	f	vulgar	489ba0d35bc7db95e803a4d632fd94c25d232792
2755	1	yakitni	jaˈkitni	n	nest	1	f	vulgar	89aed8bb87d339ee3bb4c8052b6c715f568e6fcc
2756	1	yaksuhe	jakˈsuhe	n	counter (flat; elevated surface)	1	f	vulgar	94fddc7062f5dd69ac7cc59e6c6ded6dea4acdfc
2757	1	yal	jal	n	credit (recognition)	1	f	vulgar	4fe35ce052be1470df76a190df7380f016b0e3fa
2758	1	yalb	jalb	adv	behind; back	2	f	vulgar	ededa3c281591235b909e7ee9b18ccfa7b2f23e9
2759	1	yalb	jalb	n	test	1	t	vulgar	a6804757ba6fc6b6b997b94a82b992d622b466a7
2760	1	yalbak	ˈjalbak	n	kitchen; cuisine	2	f	vulgar	d4dccf987bc5c04852d0720270fd41229196f6bf
2761	1	yalch	jalʧ	v	distort	1	f	vulgar	5cfd0f209912cc0ba327f4e8c318c7c44f363c52
2762	1	yald	jald	n	water; rain; shower	3	f	vulgar	c2af493a379575872add511c868a7cb76fe157c1
2763	1	yalp	jalp	n	theater	1	f	vulgar	ad7afcdefadfd50d1e60e63708649d72dd2014da
2764	1	yals	jals	n	glass	1	f	vulgar	45b5ff3c7adda38964d3a5f4af261df9f825ca0d
2765	1	yals mbamb	jals ᵐbaᵐb	n	glasses	1	t	vulgar	7a645912d0ee945eeb2368c88d0b52c89d41592f
2766	1	yambak	ˈjaᵐbak	n	device; appliance; gadget; fixture	4	f	vulgar	022eddef8808e30035db2a8c49000c794a3d1aad
2767	1	yanba	ˈjanba	n	sand; shore	2	f	vulgar	d2df5091204a987f631f29d821cdbdf633a6280f
2768	1	yand	jaⁿd	n	age	1	f	vulgar	abc9c480f534db63a0c6f61aac039fe1b81316d1
2769	1	yandayl	ˈjandajl	v	throw; hurl; cast; propel	4	f	vulgar	9b2a9ea5c343f722790a45d70a798ce08c353102
2770	1	yangisk	ˈjaᵑgisk	v	debate	1	f	vulgar	43495550097645a3da4f9501c31eef753ef406a6
2771	1	yanhu	ˈjanhu	n	spur	1	f	vulgar	68de0d4d012e5a8130467813197254ec9c8a80db
2772	1	yani	ˈjani	adj	main; premier	2	f	vulgar	bd189319caadd196db9582438b99dadda5fcb7ee
2773	1	yankh	janx	n	bullet	1	f	vulgar	6b3bfa133f98d7f669c667310c9549e8e94e17e4
2774	1	yanpi	ˈjanpi	v	dub	1	f	vulgar	1b62984ae3289ce65a0d9dce1e8fc9e3af9ad57a
2775	1	yanpo	ˈjanpo	n	pump	1	f	vulgar	d20b9208cf2623fd1f1ab33c38f9220d7fec349b
2776	1	yans	jans	v	rule; reign; dominate	3	f	vulgar	b10b45f4456c05deeddd524da33f1876e878ae67
2777	1	yansulch	ˈjansulʧ	n	ruler	1	t	vulgar	30f12ef99e47858d22a54359d3357f7c43c9feb6
2778	1	yaponwi	jaˈponwi	v	stress	1	f	vulgar	6fcc64bfd234906b9d60a2a6d46382be442d97bb
2779	1	yapul	ˈjapul	v	suggest; hint; imply; remind	4	f	vulgar	fe072e820749e9d2298436a064c1c1a422dc216e
2780	1	yapul	ˈjapul	n	hint	1	t	vulgar	735701659c555f5bbf9d60b8499c64e5476062fa
2781	1	yask	jask	v	push; shove; grow; press; propel; hurl	6	f	vulgar	0eb7ee96c7439582e96803b5b477550c85f8fa00
2782	1	yask ibli	jask ˈibli	n	footprint	1	t	vulgar	d48809e196d9ff20b523e268df69f995551ee8cb
2783	1	yast	jast	v	illustrate; manifest	2	f	vulgar	355d03580d7807eb53818cf6195ce2ef9631781d
2784	1	yatbolts	ˈjatbolʦ	v	shrug	1	f	vulgar	2f10bd0212a1c25a735bd90dd4e42fdb89c691b5
2785	1	yatdeyt	ˈjatdejt	n	advice	1	f	vulgar	cffbc1028545914559584717aa7b71642d5af759
2786	1	yatinyo	jaˈtinjo	n	sex	1	f	vulgar	eddff96bf849ff8d451ad5f6afdffc983df26123
2787	1	yatn	jatn	n	image; appearance (looks)	2	f	vulgar	77423299cc0974dfbf729598f7cba78e104d1614
2788	1	yatse	ˈjaʦe	n	youth	1	f	vulgar	f22418b0381ec27e24501fc11fad23ce9fc1c620
2789	1	yatsi	ˈjaʦi	v	hire; rent; recruit	3	f	vulgar	fd53c62840b2371b0fdc562bb4203106186e2408
2790	1	yawch	jawʧ	v	scatter	1	f	vulgar	b88f4ece19278725a8108baa21b86ff708e209cb
2791	1	yawpuchu	jawˈpuʧu	v	send; transfer	2	f	vulgar	a3512fa8df0299c938b0b05f8f23a1d14bc3b69b
2792	1	yayt	jajt	adv	where	1	f	vulgar	8c25bafc3638eb9998757f9f80343fb7c44e9805
2793	1	yayta	ˈjajta	n	disgust	1	f	vulgar	04aea0366b11cd8086d2dbbae18f7f429bed777f
2794	1	yayto	ˈjajto	n	currency	1	f	vulgar	a8253cfac6be214b5fb8e1e1b09fa520eb4f0543
2795	1	ye	je	n	night	1	f	vulgar	d2961f44e9beaec01bf7a956eb7845ebb7c1f434
2796	1	ye nal	je nal	n	midnight	1	t	vulgar	5523177651d69ddee386c6863bac78c3e40718a2
2797	1	yebn	jebn	n	virus	1	f	vulgar	7e5c7801a3e39d5cf3f4894d5f9b042d4d917eb1
2798	1	yedodn	ˈjedodn	v	dine	1	f	vulgar	0c0a590b52b6752d324e815afc95ac57d862eaac
2799	1	yehi	ˈjehi	n	topic; theme	2	f	vulgar	a334c057e84e98d8e2a33af1bf531f32d9031a03
2800	1	yehkab	ˈjehkab	n	gauge	1	f	vulgar	2f85b3982a9a4c6f32fa6b10156a0569d0b864dd
2801	1	yeho	ˈjeho	n	posture (bodily position)	1	f	vulgar	d17cfc8fa4199fcb503dedcf8ef4249196b550ea
2802	1	yehuhkesk	jeˈhuhkesk	n	thread; strand	2	f	vulgar	8201ed94173ce03ed16345fba9a46353a77feaaa
2803	1	yek	jek	v	set up	1	f	vulgar	ec2197c9717213a88460be9a3337f64bcbd5ad89
2804	1	yeke	ˈjeke	n	cigarette; cigar	2	f	vulgar	592fc495f3b0f3b887fd664c9c08419ad2c74324
2805	1	yekhi	ˈjekhi	adj	close; accurate	2	f	vulgar	77eb592d67671755f6f3492bed2612d34c206422
2806	1	yekhna	ˈjexna	n	chain; link	2	f	vulgar	45c2458ac7cfb5508671a8b59a6f16f22f326258
2807	1	yekhna utte	ˈjexna ˈutte	n	necklace	1	t	vulgar	a9aaa25fac5b931480a3461a27974bdf6b9b4e01
2808	1	yekso	ˈjekso	adj	due	1	f	vulgar	cb9dca5e731dc7213ffb20a79547fd01a7745b5b
2809	1	yeld	jeld	prep	near	1	f	vulgar	b38f6a45e3b27d7b1bc0b638e04501710f18ad66
2810	1	yelp	jelp	n	wrist	1	f	vulgar	efa0bb2d5dc14c20a1f8fc4bee20e74f318bc4db
2811	1	yels	jels	n	excrement; sewage	2	f	vulgar	245aab4aa1da35fe374fff9a32e4ea37e920ebbc
2812	1	yelts	jelʦ	v	balance	1	f	vulgar	726282547728f01b639f869594cf979e9508677f
2813	1	yemb	jeᵐb	v	arm	1	f	vulgar	3a71493faee5ce54c5aae031306f7447febd652e
2814	1	yenbo	ˈjenbo	n	grid	1	f	vulgar	8100e6059b1e70a0d189d5ac09a8c5d4f5d84ae5
2815	1	yende	ˈjende	n	chick (girl)	1	f	vulgar	2c5f2eb73e950b7cb8bd83760c37410ac8c42394
2816	1	yeng	jeᵑg	prep	including	1	f	vulgar	2b3262a1b80d227fab94c32c2e4039090790a653
2817	1	yenkh	jenx	adj	wet; damp; moist	3	f	vulgar	f925bca61ca730aa1c25b08b4800a5d611aceffe
2818	1	yenpa	ˈjenpa	n	millennium	1	f	vulgar	cb0f787986e831b7d0cb84663e949389b5d3725b
2819	1	yenw	jenw	v	remark	1	f	vulgar	3fe9ba69e17abf4b038ca4abcf6d09b792ff0abf
2820	1	yes	jes	n	eagle	1	f	vulgar	93ad4718d3991d5a1fc2b8c0eea5d68762fe0bca
2821	1	yesk	jesk	n	plane	1	f	vulgar	a2f1985d749e6fb9afbf9946eace46aeb82cb9af
2822	1	yeteld	ˈjeteld	n	lump	1	f	vulgar	cbaad6bf4da4a319f5914a0c4247fce18a59ff3b
2823	1	yetgeg	ˈjetgeg	n	pact	1	f	vulgar	32733137c9f81093abbf5ff035249deb878ca7fa
2824	1	yetkhi	ˈjetxi	adj	antique	1	f	vulgar	b6f9928248f4ee7b485136f6493204857596032c
2825	1	yetn	jetn	v	recycle	1	f	vulgar	e480fbb0934e82860425090aa1a3261df06b8121
2826	1	yets	jeʦ	v	accuse	1	f	vulgar	15d14aeb4163075eb9638268fd6c166a15c1db62
2827	1	yetyi	ˈjetji	v	refer; attribute	2	f	vulgar	a14f6638f3a86d83542c6e05b995d97bf36182d3
2828	1	yews	jews	v	fade; evaporate	2	f	vulgar	5082193ba766933e6d7c7d9e0f11fa7f44fbd79b
2829	1	yewts	jewʦ	n	lock	1	f	vulgar	35dcf110e42f5608a2c081021f30b5461e303ebf
2830	1	yewtsig	ˈjewʦig	n	key	1	f	vulgar	28ffcbba0d48854c05737aa0180b1e9025661aef
2831	1	yewtsulch	ˈjewʦulʧ	n	locksmith	1	t	vulgar	7c5b6f42e67552f887200bd92dd2cbe015596357
2832	1	yeyle	ˈjejle	n	effect	1	f	vulgar	e0aafeb2a42386db3177951046027e629bec43e5
2833	1	yeyt	jejt	n	snake	1	f	vulgar	9b8d94123ae03481bca0b8a1e26910899a980f71
2834	1	yeytato	jejˈtato	v	sink	1	f	vulgar	bac30158d729cd9b11b83e593d40cb09c9f3f639
2835	1	yi	ji	pron	who	1	f	vulgar	ee9f73f75e22761f6228c407e9d98ec9d2195d28
2836	1	yi	ji	pron	us	1	f	vulgar	1430513a5fe8a892cb15e463a94f3684e4400b9a
2837	1	yibn	jibn	n	fairy	1	f	vulgar	7b31cda6ba2254c75cb932d5eb6cd873c90d7a8d
2838	1	yibsi	ˈjibsi	n	behavior	1	t	vulgar	2e871000172d2de0b9edab9898a794d477986b11
2839	1	yibsi	ˈjibsi	n	action (movement)	1	t	vulgar	dd854336c1a2bdacc5e285991b5e34d622c5f638
2840	1	yich	jiʧ	n	trade	1	f	vulgar	77d097cb34f623946b6967ffba74825277e95e4f
2841	1	yicho	ˈjiʧo	n	cane	1	f	vulgar	41ca007023d0d521c3e1fd2e661be587a3700831
2842	1	yid	jid	v	forget; ignore; overlook	3	f	vulgar	93501af3049b0ed17b8f25fb0fdd8cb4990d2ff7
2843	1	yide	ˈjide	n	minute	1	f	vulgar	29c29125c22cd523c708b75103e25488a3e332d0
2844	1	yidik	ˈjidik	v	crush; grind; crumble	3	f	vulgar	8d8568b15113e8930fec7a4ce06eacd195a517c4
2845	1	yigch	jigʧ	adj	gorgeous; handsome	2	f	vulgar	5d78eace28df9649654ffbedf2c37983e61dcd08
2846	1	yihwo	ˈjihwo	adv	how	1	f	vulgar	dedbd93dbd68aef1a76bd9294c0272aac9f29c2b
2847	1	yik	jik	n	place; location; point; position (location)	4	f	vulgar	fe117455b54055ad5eb89dcdeb9537c843041a36
2848	1	yik	jik	v	place	1	t	vulgar	8070065bc14e7a6b864869600bed1a522081e659
2849	1	yikapwag	jiˈkapwag	n	aunt	1	f	vulgar	8440b9c9a1586f87b72c504fee38b9cd4a277a3b
2850	1	yikels	ˈjikels	n	germ; bacteria	2	f	vulgar	7f1a320b4f3549f49cefd538a1f526ce41c41ffb
2851	1	yikh	jix	prep	above	1	f	vulgar	c979d7755579d9c96675a0f0cbc79e3f32bc05a3
2852	1	yil	jil	n	parliament	1	f	vulgar	eed6fcefeb4a2ea6eb239a4743105f7f377263e5
2853	1	yilb	jilb	n	engine; motor	2	f	vulgar	f257b470369f68f19289fc37e594843cf2c20aee
2854	1	yild	jild	n	mirror	1	f	vulgar	f698261960099c4f7e8dda6ce1dc0486b2115276
2855	1	yilkib	ˈjilkib	n	mistress	1	f	vulgar	3b87adc3e26ec95f4733b1a5bf0d172b2cd79a99
2856	1	yilla	ˈjilla	n	music	1	f	vulgar	ff7c81fea6ddd942d05b616ea9a111df2c9865fa
2857	1	yilo	ˈjilo	n	slave; servant	2	f	vulgar	8c6c8c2cc66809fc6dc6cd6800f319881c4f9ab5
2858	1	yilp	jilp	n	existence	1	t	vulgar	881a8e61315d6f5863ba9e4206a028371e0ad118
2859	1	yils	jils	adj	rare; funny	2	f	vulgar	2d0ef998713c8fadffd6d0d284278146ce460452
2860	1	yilt	jilt	n	gas	1	f	vulgar	544b2a75c61b32debccf7772c76875a6a01ebf11
2861	1	yilts	jilʦ	v	cut; snip; tear; rip	4	f	vulgar	3e2b7bcd89d21e833506f9d0e4e198fad61d9748
2862	1	yiltsik	ˈjilʦik	n	cut	1	t	vulgar	2db3ed5f1920b8aeed92ac584d404d53f3da7b8f
2863	1	yimb	jiᵐb	v	rate	1	f	vulgar	31217c214435e1b89e58d067ab9a987a54892dbe
2864	1	yimb	jiᵐb	n	rate	1	t	vulgar	6a945c117f7a45c90ad2121f502b2cff33ffa0a1
2865	1	yinbu	ˈjinbu	n	example	1	f	vulgar	b951b85de4ea08293fb5f9800834f5ab2a5a2eaf
2866	1	yind	jiⁿd	n	orphan	1	f	vulgar	689bf62724ab7662a100db718e8e775449187eb0
2867	1	ying	jiᵑg	n	nose	1	f	vulgar	f64bb4e111e63a7632e5b4f1daf2f1c0991c8dc7
2868	1	ying kikh	jiᵑg kix	n	beak	1	t	vulgar	427c514b5407b6e67e6aff8249d87dd41037ec38
2869	1	yinkh	jinx	adj	scared; afraid	2	f	vulgar	02bd49125640ad9a74bf264f951789f946da1ec4
2870	1	yins	jins	n	supervisor	1	f	vulgar	0e92641096ded7e3084f93702bbb49b805d7687f
2871	1	yipech	ˈjipeʧ	n	terror	1	f	vulgar	bdf425f0389dc1fa90efaf85564f16ce917da4d1
2872	1	yipeghi	jiˈpeghi	v	publish	1	f	vulgar	c91d8c79840d4867ee3ceed0964400648c2a5b00
2873	1	yipo	ˈjipo	v	wipe	1	f	vulgar	81bc9a16cfa074ed914f751683556f35ec4781f8
2874	1	yis	jis	adj	safe	1	f	vulgar	eaf790c76eeaef32c22d08d93ff6fae75a24452b
2875	1	yisk	jisk	n	fact	1	f	vulgar	bf81658d9cf0e1ac1485e6f0a0f3559da3422ba8
2876	1	yist	jist	n	pain; wound	2	f	vulgar	514ff076ca863f0d24ed209a74952b43689bacb6
2877	1	yiting	ˈjitiᵑg	adj	large; huge	2	f	vulgar	44784809037131537b697d98ce69dc1de512ac62
2878	1	yitn	jitn	n	opinion	1	f	vulgar	99fc7f9684b186bf60e8deaa090a0bffeb9fe519
2879	1	yits	jiʦ	n	budget	1	f	vulgar	4caf39028697f915e3455055d88911f45e399a31
2880	1	yitslost	ˈjiʦlost	v	terminate	1	f	vulgar	e1ee2e0c5a64c0c7bdfa42e345160871e1b9cf6f
2948	1	yuchopa	juˈʧopa	n	control	1	t	vulgar	97d706b23094cca8677e354753af79006dc4ac69
2881	1	yittag	ˈjittag	prep	alongside; as well as	2	f	vulgar	39b3dc45b16ca1efbf933f1eefede135218762a0
2882	1	yitya	ˈjitja	v	polish; shine	2	f	vulgar	95a1146898c9161e9135ea01de81c2919dafa003
2883	1	yiwch	jiwʧ	n	hat	1	f	vulgar	461c8625cf6bc679c78cd7c820f681a0919ffb6b
2884	1	yiwid	ˈjiwid	v	insult; offend	2	f	vulgar	c6c59e089e5c6846de225fcfc93d9ddb18dee9dd
2885	1	yiwidi	jiˈwidi	adj	offensive	1	t	vulgar	fe02b9d03e56665603776b85152315fb0ddba25c
2886	1	yiwpo	ˈjiwpo	n	king; emperor	2	f	vulgar	f13443e80dc6c4f591a6246035ccc8daf9e3c77a
2887	1	yiwponw	ˈjiwponw	n	fountain	1	f	vulgar	c9943ff320e6a21b9ab2449b64559ac9ff164d1c
2888	1	yiws	jiws	n	spring (coil)	1	f	vulgar	34d8c2ada7564a1f773df7ea81e16f404d41a3fb
2889	1	yiwts	jiwʦ	adv	very; really; pretty	3	f	vulgar	97be9747477773ced82b52e23afb1fae781e082e
2890	1	yiwus	ˈjiwus	n	north	1	f	vulgar	c70dc9058d42f7f5cde50edcedce61446cdd9bd5
2891	1	yo	jo	adj	small; little; miniature; narrow	4	f	vulgar	665289b8540d437728910715309bb18be5ca6984
2892	1	yoba	ˈjoba	n	holiday; vacation	2	f	vulgar	47ad2e67cc7a1535d9c753ba732c0e943e62709a
2893	1	yobbulkh	ˈjobbulx	n	attic	1	f	vulgar	f449e252ab6816c50e232a6c12951c3da85d2445
2894	1	yobsal	ˈjobsal	n	service	1	t	vulgar	c097d3e21e271e5378d27d34578e96a7c0779806
2895	1	yobsal	ˈjobsal	n	treatment	1	t	vulgar	f2a68fd4e1084fa6244fcbe35819de493ba02d9a
2896	1	yocha	ˈjoʧa	n	fury	1	f	vulgar	9018205b4f9e9a1a3fd55f521ff11cb9ee370bd8
2897	1	yod	jod	v	bend; fold	2	f	vulgar	14cf5afac19b5e32c7406f5a1a2844cda1f61fb9
2898	1	yodeyk	ˈjodejk	v	innovate	1	f	vulgar	a2cc1a80f62451a38a8b2c012c445ca52316291e
2899	1	yodn	jodn	v	resemble	1	f	vulgar	068f6870a1ebd7cf3ec75ad1c9aa720979829b2b
2900	1	yogdu	ˈjogdu	n	arena; stadium	2	f	vulgar	6a3515120eb896a6736edbfa5237c8f3706afd5f
2901	1	yoghusk	ˈjoghusk	n	poem	1	f	vulgar	e2eb392e5b7126d951290ec395801162a1c9b44f
2902	1	yoghuskulch	jogˈhuskulʧ	n	poet	1	t	vulgar	ea90d5845b8d86be68c2684d4a544becf438853a
2903	1	yohbe	ˈjohbe	n	sewage	1	f	vulgar	2abd4c81e9acecde143117a62be46247f94dda4e
2904	1	yohi	ˈjohi	n	propaganda	1	f	vulgar	d368e2aef0d93afafe47160f8e1c3694b4029c4b
2905	1	yohinbe	joˈhinbe	n	noise	1	f	vulgar	b34d93f51fee60f8feeba8bedbd4629bbe64b53f
2906	1	yohwa	ˈjohwa	n	address	1	f	vulgar	8c181a577c8e81f656e92399a61ab87a6bf93505
2907	1	yok	jok	n	side	1	f	vulgar	f031fd6280654ff72ad92e7a912b0aedd90f3d14
2908	1	yok	jok	n	permission	1	t	vulgar	49c20e83b12c1f338bd7a673056180c8b44a1b8c
2909	1	yokh	jox	v	pass; happen; occur; expire; excel	5	f	vulgar	a4650e03c241c010a417c2f7d4bdb1c06ea012e3
2910	1	yokha	ˈjoxa	n	priority	1	f	vulgar	0fbe4a04f419b7832077e8c26caac76543653b0b
2911	1	yokhko	ˈjoxko	n	chief	1	f	vulgar	88b609f0efe0509850f853738da11ba183877ac6
2912	1	yokhsipto	joxˈsipto	v	shave; trim; skim	3	f	vulgar	ac138658ecd52e34fe79da6ded28b49ef0d71af4
2913	1	yolch	jolʧ	adj	important	1	f	vulgar	42ff42c558d0ea45f848680cc036f002056f8d31
2914	1	yolchi	ˈjolʧi	v	elevate	1	f	vulgar	3c10a31283f677ab12c8bc526f611b0226ab4c53
2915	1	yolchik	ˈjolʧik	n	elevation	1	t	vulgar	773db1059cf8d3568126405ae25811b6e57fab07
2916	1	yold	jold	n	eyeball	1	f	vulgar	6f837eb068438a703cfdcf8c5f02cdfc9c6114f8
2917	1	yole	ˈjole	n	warrant	1	f	vulgar	b12e28eecfb551a42ce0e796570b6be2ae9ba721
2918	1	yolkh	jolx	adj	old; mature; ripe	3	f	vulgar	7f8d289d235e813683b95ffe7ae1e8ea0c6d1fa4
2919	1	yolkhedya	jolˈxedja	adj	ancient	1	t	vulgar	ca927247a538c931b0b61a5ec186e8599f86df86
2920	1	yoll	joll	n	toilet	1	f	vulgar	812b7dc18ce0336aa53d7cd3c7f91ff8f7cd4839
2921	1	yolt	jolt	n	professor	1	f	vulgar	e46944663866a347364792f61f235c8a77f75589
2922	1	yomb	joᵐb	n	dust; powder	2	f	vulgar	039358fdad9b3a5ac75d95735c71265d2fd14dde
2923	1	yondodek	jonˈdodek	v	pay; spend	2	f	vulgar	e2705f373c4127c54105c0798ae5ac8f88de46ca
2924	1	yondoyk	ˈjoⁿdojk	n	fracture	1	f	vulgar	051b6ba772a2e52ea103dab0303f1bb57f2f8438
2925	1	yons	jons	adv	out	1	f	vulgar	a8b647dbfda10511d73f0cdf9ea2485b4399e20c
2926	1	yonw	jonw	n	arrow (weapon); arrow (sign)	2	f	vulgar	a821401ec1496642a84add3312b34e25eb152708
2927	1	yosilp	ˈjosilp	n	tailor	1	f	vulgar	688cca0792fb9ad3515eebc2899308ff37404fda
2928	1	yoso	ˈjoso	n	landlord	1	f	vulgar	8e0f087d86336524070b07a7f9d8e0d3da45a44b
2929	1	yoti	ˈjoti	adv	far	1	f	vulgar	77aa6721489239e9e133353a27785c804dd4762b
2930	1	yotn	jotn	n	host	1	f	vulgar	f21b48cd26f49c58c54e19469372be6d17e2b49e
2931	1	yotna	ˈjotna	n	look; appearance (looks)	2	f	vulgar	29821bcdb37aca6cff1a2ca0166032d057692195
2932	1	yowch	jowʧ	n	species	1	f	vulgar	bd1f947b6bf888f6e546eae11a1c67b895159793
2933	1	yowkikho	jowˈkixo	n	massacre; genocide	2	f	vulgar	199facd3b508a50de6860805d47ba989a339de1e
2934	1	yowok	ˈjowok	n	constellation	1	f	vulgar	01ea0486fc3430c7689d3669a6614292aca962ed
2935	1	yows	jows	n	painting	1	f	vulgar	8cbd701460547aa9aeca0b7d3b89c6126ad6ff1c
2936	1	yoyt	jojt	v	knock	1	f	vulgar	507758ddbd7e6de5b6432775f2281a0dc9881c19
2937	1	yoytes	ˈjojtes	n	gravity	1	f	vulgar	0f970553ae66a1263d481932fcfd04557a90364f
2938	1	yu	ju	v	ask (invite)	1	f	vulgar	afe980c5fc2739fdca4840ef6f0431618b323ef4
2939	1	yuch	juʧ	n	honor; pride	2	f	vulgar	c51beac61a55958e5abe48f60b7ec3cb41d0e6c9
2940	1	yuchewsi	juˈʧewsi	n	decision	1	t	vulgar	e3291313644ab01330968766e3613da4c27e4115
2941	1	yuchilb	ˈjuʧilb	n	agreement	1	t	vulgar	727054c287f3ef45bc5f87a4a7b62971b20a46a0
2942	1	yuchine	juˈʧine	n	preparation	1	t	vulgar	c9af798efdf8b2fcd5914f71d366c24876962fdb
2943	1	yuchipkho	juˈʧipxo	v	graze (touch); skim	2	f	vulgar	529d3c8e2815ab35d75466ced9e0891fe56e12b1
2944	1	yuchnekhe	juʧˈnexe	adj	elite	1	f	vulgar	f64a5e90bbacd4ccada44fe026e783ed135317b1
2945	1	yucho	ˈjuʧo	n	thought	1	t	vulgar	c5c6f1303511313eb3bc618886f26b7a868c6155
2946	1	yucho	ˈjuʧo	n	analysis	1	t	vulgar	711fe0489301427bdaecad653477d045499ea681
2947	1	yucho	ˈjuʧo	n	exam	1	t	vulgar	c11ba8ee0f4157e6098ed50e6310dca74bc3dd3e
2950	1	yudyo	ˈjudjo	adj	eager	1	f	vulgar	d5ebb97fa188690c9a6b657c7e6d951236c4402f
2951	1	yug	jug	v	involve; entail	2	f	vulgar	77d1dabb6a8b96106380c129d3a0d928251ac041
2952	1	yugch	jugʧ	v	waste	1	f	vulgar	7db42c7ab238c5a8a62e3f8062635d53780f2858
2953	1	yugisse	juˈgisse	n	pleasure	1	t	vulgar	74c1999f223791c7a9a73a3882c9c0bc0d187c1c
2954	1	yugok	ˈjugok	n	appearance (act of appearing)	1	t	vulgar	31f57693b649dd2f6eb559b3704943112e4266ff
2955	1	yuhi	ˈjuhi	n	feeling	1	t	vulgar	de7e4cd154aecab7db72705b94350b5ba12805ec
2956	1	yuhigch	ˈjuhigʧ	n	description	1	t	vulgar	ec90259f5c3a0efca956a1dc13eb750155250364
2957	1	yuhild	ˈjuhild	n	intervention	1	t	vulgar	b25fee39851b0e6842eea1982ca530daed9ce338
2958	1	yuhkewts	ˈjuhkewʦ	v	keep (not return)	1	f	vulgar	8ed9010cac4104907b76a78f1f3177ab6bb80465
2959	1	yuhonans	juˈhonans	n	proof	1	t	vulgar	83d5af10a548dc664d1dbccdd088c4f307c6471a
2960	1	yuhongo	juˈhoᵑgo	n	choice	1	t	vulgar	1d732d622575a92028abda742d5279af54d8566d
2961	1	yuhuginne	ˌjuhuˈginne	n	protection	1	t	vulgar	a3daffe3a570cfa67cc8fc6e0155284896eadc4e
2962	1	yuk	juk	v	request	1	f	vulgar	2f4a478e2296f08430b9dde23686c33f8fb04640
2963	1	yukalt	ˈjukalt	n	discovery	1	t	vulgar	5c34fc030d74215f0e6615fc4f549dc90bcdf0ef
2964	1	yukanpohas	ˌjukanˈpohas	n	growth	1	t	vulgar	b035daaf6df0cdaee5400a566ef5d253b9762ca0
2965	1	yukhall	ˈjuxall	n	arrival	1	t	vulgar	89c74359d3a30c0d0d745925d3d5b8501fbe8624
2966	1	yukhans	ˈjuxans	n	memory	1	t	vulgar	e3f6d7ba053d3230c46018cf06ae1badcc374c0b
2967	1	yukhans	ˈjuxans	n	recognition	1	t	vulgar	67e7fa90338e4c3af7b01068d4fcc3f593294ef1
2968	1	yukhest	ˈjuxest	n	explanation	1	t	vulgar	030e1f62f8ef86a3eab9d16b174c6e88def0e570
2969	1	yukhi	ˈjukhi	v	appreciate	1	f	vulgar	9f9af61ff9f53c643da0bee2869e08ab29ebf994
2970	1	yukhilt	ˈjuxilt	n	circulation	1	t	vulgar	2e735a6bfcdb629c262eace169b6ea3d4e6b42ba
2971	1	yukhob	ˈjuxob	adv	then	1	f	vulgar	516c22f3cb450ba4d60c7811d417d4986fd8d37d
2972	1	yukhund	ˈjuxuⁿd	n	reflection	1	t	vulgar	3bb6f7dfdc7a95df3917746d60c9fd191a722215
2973	1	yukilt	ˈjukilt	n	study	1	t	vulgar	8e439750545f870080c58c25643ae5370f953361
2974	1	yukinchak	juˈkinʧak	n	cost	1	t	vulgar	f179bf53f7f2ac29ceb1434a5dcd36d852412bb7
2975	1	yukipte	juˈkipte	n	response	1	t	vulgar	c96622b6afb953b7ca78574941b3c81bcc11bca4
2976	1	yukisk	ˈjukisk	n	settlement (village)	1	t	vulgar	e7a3bab2c4798d01904407eed8429cae4ef8ba29
2977	1	yukuehkits	ˌjukuˈehkiʦ	n	start; beginning	2	t	vulgar	6b83734287e6a6217c6ef4fa708e9921edefee93
2978	1	yukuhloch	juˈkuhloʧ	n	victory	1	t	vulgar	07c83799c1bc44c487e30fbe821ffe576f2e690d
2979	1	yul	jul	n	atom	1	f	vulgar	87ce0123c11a121cae85e7dd3cfa1a5f6e0956c6
2980	1	yulako	juˈlako	n	argument	1	t	vulgar	be721af6285ac332a0a46d107a5cc97b9c67f8bb
2981	1	yuld	juld	n	clash	1	f	vulgar	02302d09baea39baafb559d2e2f02c9350e69c0e
2982	1	yuled	ˈjuled	n	death	1	t	vulgar	13a56e4bd2f4feb5fd3219b2d6e01602c2baa7a7
2983	1	yulild	ˈjulild	n	hearing	1	t	vulgar	7dfe6316a19137943e8e91d34e07ee1044e980e5
2984	1	yulitsu	juˈliʦu	n	entrance	1	t	vulgar	01d9962bbff6b6c4533600b0362fdd561e9dfd1c
2985	1	yulonchu	juˈlonʧu	n	emphasis	1	t	vulgar	a88da7228db5ab3e02932a498a0d60e08d2bfcf5
2986	1	yulp	julp	n	atmosphere; mood	2	f	vulgar	b6a9b326d5bd67c4c3c9ce5c4209ccefe737dbe8
2987	1	yults	julʦ	v	report	1	f	vulgar	fbfa52e7e06aa2fafb797a177581492833045331
2988	1	yults	julʦ	n	report	1	t	vulgar	2a9f9ec4c54512a52de7dbcbdc8ac7601816d2fc
2989	1	yumb	juᵐb	n	affection	1	f	vulgar	a647d43760504f50b3ae089026d528fd0c1a98d2
2990	1	yumbewtidn	juˈᵐbewtidn	n	repetition	1	t	vulgar	33486718f217bf9a31219f7614355b67537f88d9
2991	1	yumbilt	ˈjuᵐbilt	n	movement; motion	2	t	vulgar	41c7a9b9da0b42ff60fa8ea04327d2833edf5c67
2992	1	yund	juⁿd	adj	similar	1	f	vulgar	52feae162c501ced3b068a044044e0329a97f422
2993	1	yunda	ˈjuⁿda	n	suit; costume	2	f	vulgar	82992200be67adb6cb0e3c29686fc25b715f8b41
2994	1	yundelkh	ˈjuⁿdelx	n	election	1	t	vulgar	3d02004813e6f78101a8b38121ac8d6ea39f67ea
2995	1	yundigdo	juˈⁿdigdo	n	value	1	t	vulgar	97a1f844678ef8a1cd63f8e964b37c242f03eec3
2996	1	yundonda	juˈⁿdoⁿda	n	loss	1	t	vulgar	e6f4e39a21ac2442b799325c13a14e25b8cbda43
2997	1	yung	juᵑg	n	slope; slant; bank (river)	3	f	vulgar	66c3db095325cc2d33ed5f900be6b475e4e33461
2998	1	yungis	ˈjuᵑgis	n	return	1	t	vulgar	624c2cb7a1b79f2cbfc5daf19c68858384e22d04
2999	1	yungosk	ˈjuᵑgosk	n	defense	1	t	vulgar	709eedc7fbc7ded3e99b9293d2fde4d051a3cc97
3000	1	yuno	ˈjuno	v	blend	1	f	vulgar	44bbcdbe89ee2b8e8cacd8d5fca7015899ab00b9
3001	1	yupne	ˈjupne	adj	lazy	1	f	vulgar	795edf2944a03c5503fb74facd467242d7fd2729
3002	1	yupnupwe	jupˈnupwe	n	accessory; fixture	2	f	vulgar	262a7a85757da0fdd7138784627ad8d84dbbd36b
3003	1	yus	jus	adj	frequent	1	f	vulgar	52af8b947de9654c53103841aaec6fbd73a9d6d2
3004	1	yusk	jusk	n	boot	1	f	vulgar	4211a1d8f89202857e07e7dabb3b4c6b461fc99d
3005	1	yust	just	n	breakfast	1	f	vulgar	89773e5cd83ff649e4ec1ba56a0faf29f36b85ca
3006	1	yutgo	ˈjutgo	n	advertisement	1	t	vulgar	11ea3b59d43a2e95387f377589e4d28e11581026
3007	1	yutn	jutn	v	pause; halt	2	f	vulgar	52d2e14ebeaed74ada28a103af204efa4f46df95
3008	1	yutsuls	ˈjuʦuls	n	discussion	1	t	vulgar	ac2c41e4740147554919896727035d407a305e85
3009	1	yutsusi	juˈʦusi	n	destruction	1	t	vulgar	68da4ea503e075816b4db78ba7706207ad86d3ce
3010	1	yuwend	ˈjuweⁿd	n	division	1	t	vulgar	7d0256d1fce04692b4c9ba0d579d4ea434488342
3011	1	yuwitn	ˈjuwitn	n	kiss	1	t	vulgar	ce8ad1228030adce471666f4d1d82ca9d5558dc6
3012	1	yuwob	ˈjuwob	n	flight	1	t	vulgar	a40493dd76bff103319e1c0893970f1bc8f53d7f
3013	1	yuyapul	juˈjapul	n	suggestion	1	t	vulgar	4eb14004fda9e4c505c623e44b09ceee63132d22
3014	1	yuyask	ˈjujask	n	pressure	1	t	vulgar	6abacb90fccb9eeeca4387b088438df48fb25ec8
3015	1	yuytul	ˈjujtul	prep	during	1	f	vulgar	a1f2ffe3e3ddc9acde6486b20194610e61cff388
3016	1	kits	kiʦ	dem	these	1	f	supplement	ca37965d36c5214d945c9b8d958352c1f1bb391e
3017	1	tsedn	ʦedn	dem	those	1	f	supplement	4855212effb86b70cb6d27910b55d4ef76a7619f
3018	1	lo	lo	det	another	1	f	supplement	e5c434a277e8008ff7724f65c49cd04dcd5aecec
3019	1	gohi lo	ˈgohi lo	pron	another	1	f	supplement	0cf7ed02cb0d9664f7737781d925a16d50744749
3020	1	gohi legolp	ˈgohi ˈlegolp	pron	anyone	1	f	supplement	0f546691706329b5faaef682a2dccfe18941acc1
3021	1	gohi lo albi	ˈgohi lo ˈalbi	pron	each other, one another	1	f	supplement	9223521d094bdf994ee5bb718da659263187706a
3022	1	yi	ji	pron	whom	1	f	supplement	0ec732d9d0c83ca6bd6c9a365e77a6a40911a21c
3023	1	gohi kigch	ˈgohi kigʧ	pron	mine	1	f	supplement	8a0b89232747963ca11e39e78533d7e27066e429
3024	1	gohi o	ˈgohi o	pron	yours (singular), thine	1	f	supplement	78b04183657915ea396fd98d90c33338e28ac668
3025	1	gohi ndi	ˈgohi ⁿdi	pron	his	1	f	supplement	9d300fdb3083d0c7aeb909677bb0014e4ab8f94d
3026	1	gohi ka	ˈgohi ka	pron	hers	1	f	supplement	84277ca0b2652a0cc624573eb4745b8eecc0f290
3027	1	gohi lo	ˈgohi lo	pron	ours	1	f	supplement	30e7e335668f95c4b9c0b06b4cf844c3b7b24747
3028	1	gohi khug	ˈgohi xug	pron	yours (plural), y'all's	1	f	supplement	8cf6e744572862a3b2cb9ec7d1b8ec8d8124c871
3029	1	gohi no	ˈgohi no	pron	theirs	1	f	supplement	cd39e1e8da2664c544038392b033cac71a007154
3030	1	wad kigch	wad kigʧ	pron	myself	1	f	supplement	f40d1fa4f4de50b872da1d21ce179ed7cb6ebeb3
3031	1	wad o	wad o	pron	yourself (singular), thine self	1	f	supplement	fca52e70a10344a5f645685e3252910bfb7dbe93
3032	1	wad ndi	wad ⁿdi	pron	himself	1	f	supplement	7b5a16c32d7d0ecabae15ad9e2051fb44f12d04f
3033	1	wad ka	wad ka	pron	herself	1	f	supplement	9fb57f2631becf0c704cf15d8bfb4caeda2d0022
3034	1	otnawad lo	otˈnawad lo	pron	ourselves	1	f	supplement	5feb823d93d4a26b82352f7dc9500790146a2e52
3035	1	otnawad khug	otˈnawad xug	pron	yourselves	1	f	supplement	4985ea33fbce467bed82fec868718cd8712ee76e
3036	1	otnawad no	otˈnawad no	pron	themselves	1	f	supplement	785df04ca838af7e55901713b5732dc37b3b7608
3037	1	mba	ᵐba	v	shall	1	f	supplement	f192305aec238ab61a45ed8717fdf17541a1232f
\.


--
-- Data for Name: pos; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.pos (pos_code, label, open_class) FROM stdin;
n	noun	t
v	verb	t
adj	adjective	t
adv	adverb	t
prep	preposition/postposition	f
pron	pronoun	f
det	determiner	f
num	numeral	f
conj	conjunction	f
interj	interjection	f
dem	demonstrative	f
part	particle	f
\.


--
-- Data for Name: sense; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.sense (sense_id, lexeme_id, sense_order, gloss, gloss_norm, qualifier) FROM stdin;
1	1	1	affect	affect	\N
2	1	2	influence	influence	\N
3	1	3	persuade	persuade	\N
4	2	1	button (pushbutton)	button	pushbutton
5	2	2	knob	knob	\N
6	3	1	much	much	\N
7	4	1	vanish	vanish	\N
8	4	2	disappear	disappear	\N
9	5	1	blonde	blonde	\N
10	6	1	boat	boat	\N
11	6	2	ship	ship	\N
12	6	3	raft	raft	\N
13	6	4	yacht	yacht	\N
14	7	1	there	there	\N
15	8	1	doll	doll	\N
16	8	2	puppet	puppet	\N
17	9	1	instrument	instrument	\N
18	9	2	equipment	equipment	\N
19	9	3	fixture	fixture	\N
20	10	1	lick	lick	\N
21	11	1	salad	salad	\N
22	12	1	hangover	hangover	\N
23	13	1	whiskey	whiskey	\N
24	14	1	glance	glance	\N
25	15	1	breast	breast	\N
26	15	2	chest	chest	\N
27	16	1	none	none	\N
28	17	1	buxom	buxom	\N
29	18	1	soak	soak	\N
30	18	2	drench	drench	\N
31	18	3	saturate	saturate	\N
32	18	4	irrigate	irrigate	\N
33	18	5	marinate	marinate	\N
34	19	1	bulb (plant root)	bulb	plant root
35	20	1	supply	supply	\N
36	20	2	cater	cater	\N
37	21	1	modify	modify	\N
38	22	1	hobby	hobby	\N
39	23	1	umbrella	umbrella	\N
40	24	1	discount	discount	\N
41	25	1	mother	mother	\N
42	26	1	test	test	\N
43	27	1	each	each	\N
44	28	1	horizon	horizon	\N
45	28	2	panorama	panorama	\N
46	29	1	emit	emit	\N
47	29	2	discharge	discharge	\N
48	30	1	nice	nice	\N
49	31	1	paw	paw	\N
50	31	2	hoof	hoof	\N
51	32	1	stall	stall	\N
52	32	2	kiosk	kiosk	\N
53	33	1	bee	bee	\N
54	34	1	convince	convince	\N
55	35	1	wake	wake	\N
56	35	2	wake up	wake up	\N
57	35	3	get up	get up	\N
58	36	1	stalk	stalk	\N
59	37	1	pattern	pattern	\N
60	37	2	style	style	\N
61	37	3	rhythm	rhythm	\N
62	38	1	allocate	allocate	\N
63	39	1	leisure	leisure	\N
64	39	2	recreation	recreation	\N
65	40	1	course (direction of travel)	course	direction of travel
66	40	2	direction (way)	direction	way
67	41	1	food	food	\N
68	41	2	cuisine	cuisine	\N
69	42	1	buffalo	buffalo	\N
70	43	1	gum	gum	\N
71	44	1	clothes	clothes	\N
72	44	2	clothing	clothing	\N
73	45	1	angle	angle	\N
74	46	1	politics	politics	\N
75	47	1	politician	politician	\N
76	48	1	linguistics	linguistics	\N
77	49	1	political	political	\N
78	50	1	distinct	distinct	\N
79	50	2	apparent	apparent	\N
80	50	3	unique	unique	\N
81	51	1	rock	rock	\N
82	51	2	stone	stone	\N
83	51	3	jewel	jewel	\N
84	51	4	gem	gem	\N
85	51	5	metal	metal	\N
86	52	1	detect	detect	\N
87	53	1	hurdle	hurdle	\N
88	54	1	gun	gun	\N
89	54	2	rifle	rifle	\N
90	54	3	firearm	firearm	\N
91	55	1	table	table	\N
92	55	2	desk	desk	\N
93	56	1	debt	debt	\N
94	57	1	specific	specific	\N
95	57	2	definite	definite	\N
96	57	3	particular	particular	\N
97	58	1	comedy	comedy	\N
98	58	2	humor	humor	\N
99	59	1	naive	naive	\N
100	59	2	innocent	innocent	\N
101	60	1	prejudice	prejudice	\N
102	60	2	bias	bias	\N
103	61	1	liquor	liquor	\N
104	62	1	pile	pile	\N
105	62	2	heap	heap	\N
106	63	1	access	access	\N
107	64	1	snap	snap	\N
108	65	1	linger	linger	\N
109	66	1	nine	nine	\N
110	67	1	lease	lease	\N
111	68	1	assume	assume	\N
112	68	2	presume	presume	\N
113	68	3	deduce	deduce	\N
114	69	1	echo	echo	\N
115	70	1	ever	ever	\N
116	71	1	field	field	\N
117	71	2	country (rural area)	country	rural area
118	71	3	pasture	pasture	\N
119	71	4	garden	garden	\N
120	72	1	treason	treason	\N
121	73	1	frown	frown	\N
122	74	1	valley	valley	\N
123	74	2	canyon	canyon	\N
124	75	1	shrub	shrub	\N
125	75	2	bush	bush	\N
126	76	1	saliva	saliva	\N
127	77	1	stripe	stripe	\N
128	77	2	strip	strip	\N
129	77	3	ribbon	ribbon	\N
130	78	1	knight	knight	\N
131	79	1	rhetoric	rhetoric	\N
132	80	1	habit	habit	\N
133	80	2	ritual	ritual	\N
134	81	1	axis	axis	\N
135	81	2	axle	axle	\N
136	82	1	crack	crack	\N
137	83	1	crack	crack	\N
138	84	1	economy	economy	\N
139	85	1	economic	economic	\N
140	86	1	identify	identify	\N
141	86	2	point out	point out	\N
142	86	3	establish	establish	\N
143	86	4	diagnose	diagnose	\N
144	87	1	salt	salt	\N
145	88	1	rake	rake	\N
146	89	1	compost	compost	\N
147	89	2	fertilizer	fertilizer	\N
148	90	1	count	count	\N
149	90	2	calculate	calculate	\N
150	91	1	stack	stack	\N
151	92	1	vampire	vampire	\N
152	93	1	create	create	\N
153	93	2	found	found	\N
154	94	1	precious	precious	\N
155	94	2	rare	rare	\N
156	95	1	male	male	\N
157	95	2	guy	guy	\N
158	96	1	roast	roast	\N
159	97	1	school	school	\N
160	97	2	academy	academy	\N
161	98	1	mountain	mountain	\N
162	99	1	job	job	\N
163	99	2	task	task	\N
164	100	1	merge	merge	\N
165	101	1	liquid	liquid	\N
166	102	1	continue	continue	\N
167	102	2	keep (continue)	keep	continue
168	102	3	remain	remain	\N
169	102	4	persist	persist	\N
170	103	1	bridge	bridge	\N
171	104	1	watch	watch	\N
172	104	2	monitor	monitor	\N
173	104	3	spectate	spectate	\N
174	105	1	label	label	\N
175	106	1	suburb	suburb	\N
176	107	1	horn	horn	\N
177	107	2	penis (slang)	penis	slang
178	108	1	yank	yank	\N
179	108	2	jerk	jerk	\N
180	108	3	tug	tug	\N
181	109	1	conquest	conquest	\N
182	110	1	conquer	conquer	\N
183	111	1	darling	darling	\N
184	112	1	prefer	prefer	\N
185	113	1	teacher	teacher	\N
186	114	1	thunder	thunder	\N
187	115	1	kidnap	kidnap	\N
188	116	1	exert	exert	\N
189	117	1	mouth	mouth	\N
190	117	2	lip	lip	\N
191	118	1	lipstick	lipstick	\N
192	119	1	chat	chat	\N
193	120	1	oral	oral	\N
194	121	1	satisfy	satisfy	\N
195	121	2	indulge	indulge	\N
196	122	1	encounter	encounter	\N
197	123	1	staff	staff	\N
198	124	1	almond	almond	\N
199	125	1	shudder	shudder	\N
200	125	2	shiver	shiver	\N
201	126	1	academic	academic	\N
202	127	1	decide	decide	\N
203	127	2	judge	judge	\N
204	128	1	interior	interior	\N
205	129	1	internal	internal	\N
206	130	1	wagon	wagon	\N
207	130	2	carriage	carriage	\N
208	131	1	skirt	skirt	\N
209	132	1	title	title	\N
210	133	1	if	if	\N
211	133	2	when	when	\N
212	134	1	because	because	\N
213	135	1	flower	flower	\N
214	136	1	florist	florist	\N
215	137	1	petal	petal	\N
216	138	1	screen	screen	\N
217	139	1	news	news	\N
218	140	1	ray (of light)	ray	of light
219	141	1	experiment	experiment	\N
220	142	1	retire	retire	\N
221	143	1	specimen	specimen	\N
222	144	1	infant	infant	\N
223	145	1	cherry	cherry	\N
224	146	1	right	right	\N
225	146	2	entitlement	entitlement	\N
226	146	3	privilege	privilege	\N
227	146	4	license	license	\N
228	147	1	station (railroad; bus)	station	railroad; bus
229	148	1	shoe	shoe	\N
230	149	1	mouse	mouse	\N
231	150	1	hip	hip	\N
232	151	1	tiger	tiger	\N
233	152	1	agree	agree	\N
234	153	1	page	page	\N
235	154	1	ancestor	ancestor	\N
236	154	2	forefather	forefather	\N
237	155	1	prostitute	prostitute	\N
238	156	1	question	question	\N
239	157	1	cream	cream	\N
240	157	2	milk	milk	\N
241	158	1	lake	lake	\N
242	158	2	pond	pond	\N
243	158	3	pool	pool	\N
244	159	1	ocean	ocean	\N
245	160	1	nut	nut	\N
246	161	1	coconut	coconut	\N
247	162	1	pin	pin	\N
248	163	1	except	except	\N
249	163	2	besides	besides	\N
250	164	1	three	three	\N
251	165	1	prepare	prepare	\N
252	165	2	assemble	assemble	\N
253	165	3	summon	summon	\N
254	166	1	insurgent	insurgent	\N
255	166	2	rebel	rebel	\N
256	167	1	ring	ring	\N
257	168	1	surprise	surprise	\N
258	168	2	startle	startle	\N
259	169	1	factor	factor	\N
260	169	2	variable	variable	\N
261	170	1	serial	serial	\N
262	171	1	detain	detain	\N
263	172	1	detention	detention	\N
264	173	1	road	road	\N
265	173	2	street	street	\N
266	173	3	trail	trail	\N
267	173	4	artery	artery	\N
268	174	1	guy	guy	\N
269	175	1	bass	bass	\N
270	176	1	adventure	adventure	\N
271	177	1	man	man	\N
272	178	1	flesh	flesh	\N
273	179	1	blanket	blanket	\N
274	179	2	quilt	quilt	\N
275	179	3	sheet	sheet	\N
276	180	1	think	think	\N
277	180	2	consider	consider	\N
278	180	3	analyze	analyze	\N
279	180	4	ponder	ponder	\N
280	180	5	meditate	meditate	\N
281	180	6	inspect	inspect	\N
282	180	7	scrutinize	scrutinize	\N
283	180	8	examine	examine	\N
284	180	9	audit	audit	\N
285	180	10	probe	probe	\N
286	181	1	resident	resident	\N
287	182	1	courier	courier	\N
288	183	1	nail	nail	\N
289	184	1	intimate	intimate	\N
290	185	1	year	year	\N
291	186	1	decade	decade	\N
292	187	1	hiss	hiss	\N
293	188	1	shark	shark	\N
294	189	1	oxygen	oxygen	\N
295	190	1	shuffle	shuffle	\N
296	190	2	shift	shift	\N
297	191	1	pet	pet	\N
298	192	1	drug	drug	\N
299	192	2	medicine	medicine	\N
300	193	1	rough	rough	\N
301	193	2	raw	raw	\N
302	194	1	few	few	\N
303	195	1	theory	theory	\N
304	196	1	drugstore	drugstore	\N
305	197	1	necessary	necessary	\N
306	198	1	vagina	vagina	\N
307	199	1	wolf	wolf	\N
308	200	1	fertile	fertile	\N
309	201	1	fascinate	fascinate	\N
310	202	1	refuse	refuse	\N
311	203	1	perform	perform	\N
312	203	2	behave	behave	\N
313	204	1	thin (narrow)	thin	narrow
314	205	1	control	control	\N
315	206	1	spot	spot	\N
316	207	1	ferry	ferry	\N
317	208	1	log	log	\N
318	209	1	level (degree; stage)	level	degree; stage
319	210	1	fantasy	fantasy	\N
320	211	1	asteroid	asteroid	\N
321	211	2	comet	comet	\N
322	212	1	glove	glove	\N
323	213	1	at	at	\N
324	214	1	confuse	confuse	\N
325	214	2	distract	distract	\N
326	214	3	complicate	complicate	\N
327	215	1	gallery (art)	gallery	art
328	216	1	complex	complex	\N
329	217	1	mean (signify)	mean	signify
330	218	1	silence	silence	\N
331	219	1	mistake	mistake	\N
332	219	2	error	error	\N
333	220	1	trip	trip	\N
334	220	2	stumble	stumble	\N
335	220	3	slip	slip	\N
336	221	1	trial	trial	\N
337	222	1	intimidate	intimidate	\N
338	223	1	long	long	\N
339	224	1	tie	tie	\N
340	225	1	summer	summer	\N
341	226	1	size	size	\N
342	226	2	capacity	capacity	\N
343	227	1	outline	outline	\N
344	228	1	special	special	\N
345	229	1	especially	especially	\N
346	230	1	hot (attractive)	hot	attractive
347	231	1	impress	impress	\N
348	232	1	call (refer to by name)	call	refer to by name
349	233	1	destination	destination	\N
350	234	1	urge	urge	\N
351	235	1	freeze	freeze	\N
352	236	1	frost	frost	\N
353	237	1	harass	harass	\N
354	237	2	intimidate	intimidate	\N
355	238	1	perfume	perfume	\N
356	239	1	artillery	artillery	\N
357	240	1	migrate	migrate	\N
358	241	1	career	career	\N
359	242	1	sauce	sauce	\N
360	243	1	something	something	\N
361	244	1	receive	receive	\N
362	244	2	collect	collect	\N
363	245	1	wax	wax	\N
364	246	1	talk	talk	\N
365	246	2	speak	speak	\N
366	246	3	pronounce	pronounce	\N
367	247	1	roll	roll	\N
368	247	2	revolve	revolve	\N
369	247	3	rotate	rotate	\N
370	247	4	spin	spin	\N
371	248	1	here	here	\N
372	249	1	deaf	deaf	\N
373	250	1	step (footstep)	step	footstep
374	251	1	register	register	\N
375	251	2	book	book	\N
376	252	1	vein	vein	\N
377	253	1	queen	queen	\N
378	254	1	silk	silk	\N
379	254	2	thread	thread	\N
380	255	1	stamp	stamp	\N
381	256	1	worker	worker	\N
382	256	2	employee	employee	\N
383	257	1	manufacture	manufacture	\N
384	258	1	complex	complex	\N
385	259	1	visit	visit	\N
386	260	1	empire	empire	\N
387	261	1	glow	glow	\N
388	261	2	sweat	sweat	\N
389	262	1	sort	sort	\N
390	262	2	arrange	arrange	\N
391	263	1	steal	steal	\N
392	263	2	kidnap	kidnap	\N
393	263	3	rob	rob	\N
394	263	4	snatch	snatch	\N
395	264	1	happy	happy	\N
396	265	1	might	might	\N
397	266	1	peace	peace	\N
398	267	1	basket	basket	\N
399	268	1	escape	escape	\N
400	268	2	flee	flee	\N
401	268	3	dodge	dodge	\N
402	269	1	bag	bag	\N
403	269	2	luggage	luggage	\N
404	269	3	baggage	baggage	\N
405	269	4	equipment	equipment	\N
406	270	1	you all	you all	\N
407	271	1	backpack	backpack	\N
408	272	1	letter (of an alphabet)	letter	of an alphabet
409	273	1	accountant	accountant	\N
410	274	1	chapter	chapter	\N
411	275	1	upper class	upper class	\N
412	276	1	use	use	\N
413	276	2	utilize	utilize	\N
414	276	3	manipulate	manipulate	\N
415	276	4	exert	exert	\N
416	277	1	use	use	\N
417	278	1	warn	warn	\N
418	278	2	alert	alert	\N
419	279	1	get	get	\N
420	279	2	obtain	obtain	\N
421	279	3	take	take	\N
422	279	4	acquire	acquire	\N
423	280	1	beverage	beverage	\N
424	281	1	yellow	yellow	\N
425	281	2	orange	orange	\N
426	281	3	brown	brown	\N
427	282	1	swallow	swallow	\N
428	283	1	vibrant	vibrant	\N
429	284	1	note	note	\N
430	285	1	front	front	\N
431	285	2	facade	facade	\N
432	286	1	stamp	stamp	\N
433	286	2	press	press	\N
434	287	1	burst	burst	\N
435	287	2	explode	explode	\N
436	287	3	blow up	blow up	\N
437	287	4	blast	blast	\N
438	288	1	trouble	trouble	\N
439	289	1	one	one	\N
440	290	1	census	census	\N
441	291	1	grandmother	grandmother	\N
442	292	1	much	much	\N
443	293	1	yogurt	yogurt	\N
444	294	1	pottery	pottery	\N
445	295	1	waist	waist	\N
446	296	1	tea	tea	\N
447	297	1	corn	corn	\N
448	298	1	guide	guide	\N
449	299	1	chemical	chemical	\N
450	300	1	drink	drink	\N
451	301	1	drink	drink	\N
452	302	1	ambition	ambition	\N
453	303	1	stump	stump	\N
454	303	2	root	root	\N
455	303	3	source	source	\N
456	304	1	beyond	beyond	\N
457	305	1	dumb (speechless)	dumb	speechless
458	306	1	section	section	\N
459	306	2	piece	piece	\N
460	306	3	portion	portion	\N
461	307	1	grow up	grow up	\N
462	307	2	sprout	sprout	\N
463	308	1	coil	coil	\N
464	309	1	shine	shine	\N
465	309	2	glare	glare	\N
466	310	1	shiny	shiny	\N
467	311	1	shooting star	shooting star	\N
468	312	1	beetle	beetle	\N
469	313	1	princess	princess	\N
470	314	1	infinite	infinite	\N
471	315	1	exact	exact	\N
472	315	2	precise	precise	\N
473	315	3	definite	definite	\N
474	316	1	exactly	exactly	\N
475	317	1	chalk	chalk	\N
476	318	1	right (direction)	right	direction
477	319	1	shield	shield	\N
478	320	1	beard	beard	\N
479	321	1	compass	compass	\N
480	322	1	decay	decay	\N
481	323	1	follow	follow	\N
482	324	1	or	or	\N
483	324	2	either	either	\N
484	325	1	habitat	habitat	\N
485	326	1	brick	brick	\N
486	327	1	see	see	\N
487	327	2	understand	understand	\N
488	327	3	realize	realize	\N
489	327	4	look	look	\N
490	327	5	read	read	\N
491	327	6	perceive	perceive	\N
492	327	7	envision	envision	\N
493	327	8	foresee	foresee	\N
494	327	9	examine	examine	\N
495	327	10	peer	peer	\N
496	327	11	study	study	\N
497	327	12	anticipate	anticipate	\N
498	327	13	predict	predict	\N
499	327	14	squint	squint	\N
500	328	1	remains	remains	\N
501	328	2	remnant	remnant	\N
502	329	1	export	export	\N
503	330	1	change	change	\N
504	330	2	vary	vary	\N
505	331	1	change	change	\N
506	332	1	chart	chart	\N
507	332	2	graph	graph	\N
508	332	3	diagram	diagram	\N
509	333	1	plateau	plateau	\N
510	334	1	intestine	intestine	\N
511	335	1	interest (curiosity; concern)	interest	curiosity; concern
512	336	1	torture	torture	\N
513	337	1	anxiety	anxiety	\N
514	338	1	uncle	uncle	\N
515	339	1	stool (seat)	stool	seat
516	340	1	raise	raise	\N
517	340	2	erect	erect	\N
518	341	1	critique	critique	\N
519	342	1	criticize	criticize	\N
520	343	1	critical	critical	\N
521	344	1	triple	triple	\N
522	345	1	charge	charge	\N
523	346	1	wife	wife	\N
524	347	1	home	home	\N
525	348	1	saw	saw	\N
526	349	1	stupid	stupid	\N
527	349	2	dumb	dumb	\N
528	349	3	dull	dull	\N
529	349	4	silly	silly	\N
530	349	5	dim	dim	\N
531	349	6	blunt	blunt	\N
532	350	1	core	core	\N
533	351	1	grind	grind	\N
534	351	2	chew	chew	\N
535	352	1	dictionary	dictionary	\N
536	353	1	sorrow	sorrow	\N
537	354	1	relax	relax	\N
538	354	2	relieve	relieve	\N
539	355	1	approach	approach	\N
540	356	1	recite	recite	\N
541	357	1	literature	literature	\N
542	357	2	prose	prose	\N
543	358	1	fix	fix	\N
544	358	2	mend	mend	\N
545	358	3	repair	repair	\N
546	358	4	recover	recover	\N
547	359	1	lift	lift	\N
548	359	2	climb	climb	\N
549	359	3	boost	boost	\N
550	359	4	escalate	escalate	\N
551	360	1	mobile	mobile	\N
552	360	2	portable	portable	\N
553	361	1	sophisticated	sophisticated	\N
554	361	2	intricate	intricate	\N
555	362	1	thumb	thumb	\N
556	363	1	flaw	flaw	\N
557	363	2	defect	defect	\N
558	364	1	biscuit	biscuit	\N
559	365	1	revenge	revenge	\N
560	366	1	inhibit	inhibit	\N
561	367	1	cast	cast	\N
562	367	2	fling	fling	\N
563	368	1	dinner	dinner	\N
564	369	1	please	please	\N
565	370	1	celebrate	celebrate	\N
566	371	1	ignite	ignite	\N
567	372	1	priest	priest	\N
568	373	1	farm	farm	\N
569	374	1	farmer	farmer	\N
570	375	1	foam	foam	\N
571	376	1	justice	justice	\N
572	377	1	spectrum	spectrum	\N
573	378	1	good	good	\N
574	378	2	excellent	excellent	\N
575	378	3	fantastic	fantastic	\N
576	378	4	wonderful	wonderful	\N
577	378	5	fabulous	fabulous	\N
578	378	6	terrific	terrific	\N
579	378	7	superb	superb	\N
580	378	8	hot (attractive)	hot	attractive
581	378	9	nice	nice	\N
582	378	10	great (excellent)	great	excellent
583	378	11	moral	moral	\N
584	378	12	warm	warm	\N
585	378	13	amazing	amazing	\N
586	379	1	smart	smart	\N
587	379	2	intelligent	intelligent	\N
588	379	3	clever	clever	\N
589	379	4	wise	wise	\N
590	380	1	map	map	\N
591	380	2	layout	layout	\N
592	380	3	diagram	diagram	\N
593	381	1	cuff	cuff	\N
594	382	1	glide	glide	\N
595	382	2	slide	slide	\N
596	382	3	slip	slip	\N
597	383	1	orgasm	orgasm	\N
598	384	1	stable	stable	\N
599	384	2	steady	steady	\N
600	384	3	consistent	consistent	\N
601	384	4	compatible	compatible	\N
602	385	1	one	one	\N
603	386	1	custom	custom	\N
604	386	2	tradition	tradition	\N
605	387	1	multiply	multiply	\N
606	388	1	seem	seem	\N
607	388	2	appear	appear	\N
608	388	3	imply	imply	\N
609	389	1	enrich	enrich	\N
610	390	1	comb	comb	\N
611	391	1	fluent	fluent	\N
612	392	1	meat	meat	\N
613	392	2	fish	fish	\N
614	393	1	else	else	\N
615	393	2	otherwise	otherwise	\N
616	394	1	mustache	mustache	\N
617	395	1	whip	whip	\N
618	396	1	operate	operate	\N
619	396	2	perform	perform	\N
620	396	3	treat	treat	\N
621	397	1	bunch	bunch	\N
622	397	2	array	array	\N
623	398	1	hard	hard	\N
624	398	2	difficult	difficult	\N
625	398	3	firm	firm	\N
626	399	1	drain	drain	\N
627	400	1	sewer	sewer	\N
628	401	1	alphabet	alphabet	\N
629	402	1	noble	noble	\N
630	403	1	reveal	reveal	\N
631	404	1	oval	oval	\N
632	405	1	no	no	\N
633	406	1	mix	mix	\N
634	407	1	soup	soup	\N
635	407	2	broth	broth	\N
636	408	1	room (space)	room	space
637	408	2	capacity	capacity	\N
638	409	1	forge	forge	\N
639	410	1	bump	bump	\N
640	411	1	jump	jump	\N
641	411	2	leap	leap	\N
642	412	1	real	real	\N
643	412	2	authentic	authentic	\N
644	413	1	bow (decorative material)	bow	decorative material
645	414	1	spasm	spasm	\N
646	414	2	seizure	seizure	\N
647	415	1	patent	patent	\N
648	416	1	clean	clean	\N
649	416	2	clear	clear	\N
650	417	1	clean	clean	\N
651	418	1	parent	parent	\N
652	419	1	dot	dot	\N
653	420	1	spill	spill	\N
654	421	1	coherent	coherent	\N
655	422	1	race (competition)	race	competition
656	423	1	twin	twin	\N
657	424	1	mill	mill	\N
658	424	2	laboratory	laboratory	\N
659	425	1	complicated	complicated	\N
660	426	1	volunteer	volunteer	\N
661	426	2	enlist	enlist	\N
662	427	1	wind	wind	\N
663	428	1	ankle	ankle	\N
664	429	1	solve	solve	\N
665	429	2	figure out	figure out	\N
666	429	3	deduce	deduce	\N
667	429	4	deem	deem	\N
668	430	1	dress	dress	\N
669	430	2	costume	costume	\N
670	431	1	external	external	\N
671	432	1	blush	blush	\N
672	433	1	all	all	\N
673	434	1	hello	hello	\N
674	435	1	deal	deal	\N
675	436	1	dealer	dealer	\N
676	437	1	find	find	\N
677	437	2	discover	discover	\N
678	437	3	detect	detect	\N
679	437	4	encounter	encounter	\N
680	437	5	uncover	uncover	\N
681	438	1	lawn	lawn	\N
682	439	1	rigorous	rigorous	\N
683	440	1	notify	notify	\N
684	440	2	inform	inform	\N
685	441	1	wrestle	wrestle	\N
686	442	1	heart	heart	\N
687	442	2	soul	soul	\N
688	442	3	mind	mind	\N
689	443	1	smack	smack	\N
690	444	1	journey	journey	\N
691	444	2	tour	tour	\N
692	444	3	voyage	voyage	\N
693	445	1	well	well	\N
694	446	1	afternoon	afternoon	\N
695	447	1	butter	butter	\N
696	448	1	sip	sip	\N
697	449	1	fluke	fluke	\N
698	449	2	accident	accident	\N
699	450	1	plan	plan	\N
700	450	2	strategy (plan)	strategy	plan
701	451	1	plan	plan	\N
702	452	1	elegant	elegant	\N
703	453	1	hunger	hunger	\N
704	454	1	coal	coal	\N
705	454	2	charcoal	charcoal	\N
706	454	3	fuel	fuel	\N
707	455	1	period (duration of time)	period	duration of time
708	456	1	lesbian	lesbian	\N
709	457	1	bruise	bruise	\N
710	458	1	way	way	\N
711	458	2	style	style	\N
712	458	3	route	route	\N
713	458	4	direction (way)	direction	way
714	459	1	blame	blame	\N
715	459	2	accuse	accuse	\N
716	460	1	guilty	guilty	\N
717	461	1	god	god	\N
718	461	2	idol	idol	\N
719	462	1	sanctuary	sanctuary	\N
720	462	2	haven	haven	\N
721	463	1	limb	limb	\N
722	464	1	reject	reject	\N
723	464	2	veto	veto	\N
724	465	1	scout	scout	\N
725	466	1	loyal	loyal	\N
726	467	1	least	least	\N
727	468	1	lobster	lobster	\N
728	469	1	stage	stage	\N
729	470	1	credit (of money)	credit	of money
730	471	1	column	column	\N
731	471	2	pillar	pillar	\N
732	471	3	mast	mast	\N
733	472	1	about	about	\N
734	473	1	deep	deep	\N
735	474	1	controversy	controversy	\N
736	475	1	cart	cart	\N
737	476	1	crawl	crawl	\N
738	477	1	game	game	\N
739	477	2	sport	sport	\N
740	478	1	athlete	athlete	\N
741	479	1	stitch	stitch	\N
742	480	1	serious	serious	\N
743	481	1	wall	wall	\N
744	482	1	swim	swim	\N
745	483	1	platform	platform	\N
746	483	2	balcony	balcony	\N
747	484	1	ammunition	ammunition	\N
748	485	1	cook (heat food)	cook	heat food
749	485	2	cook (prepare food)	cook	prepare food
750	486	1	ice	ice	\N
751	487	1	private	private	\N
752	488	1	stir	stir	\N
753	489	1	chef	chef	\N
754	489	2	cook	cook	\N
755	490	1	tense	tense	\N
756	491	1	brag	brag	\N
757	492	1	look out	look out	\N
758	492	2	watch out	watch out	\N
759	493	1	soon	soon	\N
760	493	2	now	now	\N
761	494	1	goose	goose	\N
762	495	1	document	document	\N
763	496	1	semen	semen	\N
764	497	1	ago	ago	\N
765	498	1	hut	hut	\N
766	498	2	shack	shack	\N
767	498	3	shed	shed	\N
768	499	1	formula	formula	\N
769	500	1	casino	casino	\N
770	501	1	rod	rod	\N
771	501	2	shaft	shaft	\N
772	501	3	bar	bar	\N
773	501	4	cylinder	cylinder	\N
774	501	5	pole	pole	\N
775	502	1	high	high	\N
776	502	2	tall	tall	\N
777	503	1	complain	complain	\N
778	504	1	perfect	perfect	\N
779	504	2	pure	pure	\N
780	505	1	structure	structure	\N
781	505	2	system	system	\N
782	506	1	tornado	tornado	\N
783	507	1	sibling	sibling	\N
784	508	1	pinch	pinch	\N
785	509	1	spike	spike	\N
786	509	2	stake	stake	\N
787	510	1	dagger	dagger	\N
788	511	1	according to	according to	\N
789	512	1	ethic	ethic	\N
790	513	1	protagonist	protagonist	\N
791	514	1	dignity	dignity	\N
792	515	1	whore	whore	\N
793	516	1	blasphemy	blasphemy	\N
794	516	2	heresy	heresy	\N
795	517	1	void	void	\N
796	518	1	cult	cult	\N
797	519	1	volume	volume	\N
798	520	1	zero	zero	\N
799	521	1	speed	speed	\N
800	521	2	velocity	velocity	\N
801	522	1	patient	patient	\N
802	522	2	victim	victim	\N
803	523	1	prosecute	prosecute	\N
804	524	1	mail	mail	\N
805	525	1	vow	vow	\N
806	525	2	swear	swear	\N
807	526	1	goblin	goblin	\N
808	527	1	second	second	\N
809	528	1	violent	violent	\N
810	529	1	hood	hood	\N
811	530	1	feel (perceive; sense)	feel	perceive; sense
812	530	2	feel (sense by touch)	feel	sense by touch
813	531	1	cause	cause	\N
814	531	2	induce	induce	\N
815	532	1	cause	cause	\N
816	533	1	last (final)	last	final
817	533	2	last (previous)	last	previous
818	534	1	orc	orc	\N
819	535	1	rally	rally	\N
820	536	1	on	on	\N
821	537	1	mask	mask	\N
822	537	2	veil	veil	\N
823	538	1	pull	pull	\N
824	539	1	describe	describe	\N
825	539	2	define	define	\N
826	540	1	her	her	\N
827	540	2	it (f.)	it	f.
828	541	1	arouse	arouse	\N
829	542	1	mafia	mafia	\N
830	542	2	mob	mob	\N
831	543	1	effort	effort	\N
832	544	1	snow	snow	\N
833	545	1	snow	snow	\N
834	546	1	faint	faint	\N
835	547	1	flame	flame	\N
836	548	1	baby	baby	\N
837	549	1	intervene	intervene	\N
838	550	1	sweetheart	sweetheart	\N
839	551	1	of	of	\N
840	552	1	compromise	compromise	\N
841	553	1	mess	mess	\N
842	553	2	rubble	rubble	\N
843	553	3	debris	debris	\N
844	553	4	junk	junk	\N
845	554	1	kink (sharp twist)	kink	sharp twist
846	555	1	fur	fur	\N
847	556	1	wool	wool	\N
848	557	1	pubic hair	pubic hair	\N
849	558	1	bachelor	bachelor	\N
850	559	1	just	just	\N
851	559	2	hardly	hardly	\N
852	560	1	cannon	cannon	\N
853	561	1	spoon	spoon	\N
854	562	1	archive	archive	\N
855	563	1	lecture	lecture	\N
856	564	1	virgin	virgin	\N
857	565	1	bore	bore	\N
858	566	1	boring	boring	\N
859	567	1	sew	sew	\N
860	568	1	stain	stain	\N
861	569	1	dump	dump	\N
862	570	1	surface	surface	\N
863	571	1	ball	ball	\N
864	571	2	bullet	bullet	\N
865	571	3	circle	circle	\N
866	571	4	wheel	wheel	\N
867	571	5	ring	ring	\N
868	571	6	sphere	sphere	\N
869	571	7	disk	disk	\N
870	572	1	eyeball	eyeball	\N
871	573	1	last	last	\N
872	574	1	fury	fury	\N
873	575	1	former	former	\N
874	576	1	retrieve	retrieve	\N
875	576	2	bring back	bring back	\N
876	576	3	fetch	fetch	\N
877	577	1	ironic	ironic	\N
878	578	1	grave	grave	\N
879	579	1	graveyard	graveyard	\N
880	580	1	shame	shame	\N
881	580	2	stigma	stigma	\N
882	581	1	class	class	\N
883	582	1	lower class	lower class	\N
884	583	1	middle class	middle class	\N
885	584	1	volatile	volatile	\N
886	585	1	sweep	sweep	\N
887	586	1	fork	fork	\N
888	587	1	practice	practice	\N
889	588	1	pipe	pipe	\N
890	588	2	vent	vent	\N
891	589	1	throat	throat	\N
892	590	1	they	they	\N
893	591	1	bit	bit	\N
894	592	1	force	force	\N
895	592	2	leverage	leverage	\N
896	593	1	feel (sense by touch)	feel	sense by touch
897	593	2	feel (examine by touch)	feel	examine by touch
898	594	1	pasture	pasture	\N
899	594	2	prairie	prairie	\N
900	595	1	pen	pen	\N
901	595	2	pencil	pencil	\N
902	596	1	rival	rival	\N
903	597	1	spawn	spawn	\N
904	598	1	taxi	taxi	\N
905	598	2	cab	cab	\N
906	599	1	arrogant	arrogant	\N
907	600	1	expose	expose	\N
908	601	1	angel	angel	\N
909	601	2	saint	saint	\N
910	602	1	dove	dove	\N
911	603	1	ten	ten	\N
912	604	1	clown	clown	\N
913	605	1	scream	scream	\N
914	606	1	cartoon	cartoon	\N
915	607	1	dispose	dispose	\N
916	608	1	situate	situate	\N
917	609	1	compel	compel	\N
918	609	2	oblige	oblige	\N
919	610	1	tease	tease	\N
920	610	2	mock	mock	\N
921	611	1	quote	quote	\N
922	612	1	cough	cough	\N
923	613	1	pistol	pistol	\N
924	614	1	prove	prove	\N
925	615	1	vine	vine	\N
926	616	1	shake	shake	\N
927	616	2	rattle	rattle	\N
928	616	3	vibrate	vibrate	\N
929	617	1	hero	hero	\N
930	617	2	idol	idol	\N
931	618	1	ally	ally	\N
932	619	1	choose	choose	\N
933	619	2	select	select	\N
934	620	1	shade	shade	\N
935	620	2	shadow	shadow	\N
936	621	1	convenient	convenient	\N
937	622	1	wide	wide	\N
938	622	2	broad	broad	\N
939	623	1	energy (strength; stamina)	energy	strength; stamina
940	624	1	guilt	guilt	\N
941	625	1	hope	hope	\N
942	626	1	hope	hope	\N
943	627	1	candle	candle	\N
944	628	1	mimic	mimic	\N
945	628	2	mock	mock	\N
946	629	1	sorry	sorry	\N
947	630	1	pornography	pornography	\N
948	631	1	niche	niche	\N
949	632	1	static	static	\N
950	632	2	passive	passive	\N
951	633	1	bake	bake	\N
952	634	1	cute	cute	\N
953	635	1	leave (depart)	leave	depart
954	635	2	depart	depart	\N
955	636	1	garbage	garbage	\N
956	636	2	trash	trash	\N
957	636	3	rubbish	rubbish	\N
958	637	1	physical	physical	\N
959	637	2	tangible	tangible	\N
960	638	1	rich	rich	\N
961	639	1	fang	fang	\N
962	640	1	try (test out)	try	test out
963	640	2	test	test	\N
964	641	1	coin	coin	\N
965	642	1	word	word	\N
966	642	2	name	name	\N
967	642	3	phrase	phrase	\N
968	643	1	name	name	\N
969	644	1	often	often	\N
970	645	1	palace	palace	\N
971	646	1	colony	colony	\N
972	647	1	fertility	fertility	\N
973	648	1	plague	plague	\N
974	649	1	length	length	\N
975	650	1	tribunal	tribunal	\N
976	651	1	happiness	happiness	\N
977	652	1	vocabulary	vocabulary	\N
978	653	1	cover	cover	\N
979	653	2	protect	protect	\N
980	654	1	desert	desert	\N
981	655	1	height	height	\N
982	656	1	perfection	perfection	\N
983	657	1	violence	violence	\N
984	658	1	irony	irony	\N
985	659	1	hazard	hazard	\N
986	660	1	ridicule	ridicule	\N
987	660	2	humiliate	humiliate	\N
988	660	3	mock	mock	\N
989	661	1	width	width	\N
990	662	1	hallway	hallway	\N
991	662	2	corridor	corridor	\N
992	663	1	hierarchy	hierarchy	\N
993	664	1	passenger	passenger	\N
994	665	1	absence	absence	\N
995	666	1	success	success	\N
996	667	1	strength	strength	\N
997	668	1	bribe	bribe	\N
998	669	1	distance	distance	\N
999	670	1	universe	universe	\N
1000	671	1	grade	grade	\N
1001	672	1	foreigner	foreigner	\N
1002	673	1	liberate	liberate	\N
1003	674	1	skill	skill	\N
1004	675	1	possibility	possibility	\N
1005	676	1	gamble	gamble	\N
1006	677	1	embark	embark	\N
1007	678	1	skeptic	skeptic	\N
1008	679	1	provide	provide	\N
1009	680	1	stop	stop	\N
1010	680	2	arrest	arrest	\N
1011	681	1	furniture	furniture	\N
1012	682	1	sharp	sharp	\N
1013	682	2	acute	acute	\N
1014	683	1	society	society	\N
1015	684	1	knee	knee	\N
1016	685	1	fat (bodily substance)	fat	bodily substance
1017	686	1	tension	tension	\N
1018	687	1	beauty	beauty	\N
1019	688	1	nickname	nickname	\N
1020	689	1	corner	corner	\N
1021	690	1	sickness	sickness	\N
1022	691	1	difference	difference	\N
1023	692	1	anger	anger	\N
1024	693	1	aboard	aboard	\N
1025	694	1	nod	nod	\N
1026	695	1	polite	polite	\N
1027	696	1	stand	stand	\N
1028	697	1	upon	upon	\N
1029	698	1	sadness	sadness	\N
1030	699	1	cell (room in a prison)	cell	room in a prison
1031	699	2	compartment	compartment	\N
1032	700	1	kick	kick	\N
1033	701	1	floor	floor	\N
1034	701	2	ground	ground	\N
1035	701	3	bottom (lowest part)	bottom	lowest part
1036	702	1	trunk (of tree)	trunk	of tree
1037	703	1	fall	fall	\N
1038	703	2	collapse	collapse	\N
1039	703	3	tumble	tumble	\N
1040	703	4	topple	topple	\N
1041	704	1	between	between	\N
1042	704	2	among	among	\N
1043	705	1	interrupt	interrupt	\N
1044	706	1	buttocks	buttocks	\N
1045	706	2	ass	ass	\N
1046	707	1	drill	drill	\N
1047	708	1	major	major	\N
1048	709	1	voice	voice	\N
1049	710	1	fun	fun	\N
1050	711	1	ability	ability	\N
1051	712	1	civilization	civilization	\N
1052	713	1	power	power	\N
1053	714	1	harbor	harbor	\N
1054	715	1	truth	truth	\N
1055	716	1	subtlety	subtlety	\N
1056	717	1	darkness	darkness	\N
1057	718	1	moisture	moisture	\N
1058	719	1	potato	potato	\N
1059	720	1	assassinate	assassinate	\N
1060	721	1	assassin	assassin	\N
1061	722	1	which	which	\N
1062	723	1	them	them	\N
1063	724	1	which	which	\N
1064	725	1	center	center	\N
1065	725	2	heart	heart	\N
1066	725	3	hub (center of activity)	hub	center of activity
1067	726	1	rail	rail	\N
1068	727	1	work	work	\N
1069	728	1	trend	trend	\N
1070	729	1	tuna	tuna	\N
1071	730	1	edit	edit	\N
1072	730	2	revise	revise	\N
1073	731	1	leg	leg	\N
1074	731	2	foot	foot	\N
1075	731	3	thigh	thigh	\N
1076	732	1	ham	ham	\N
1077	733	1	act	act	\N
1078	733	2	behave	behave	\N
1079	734	1	pub	pub	\N
1080	734	2	bar (pub)	bar	pub
1081	735	1	silent	silent	\N
1082	736	1	jersey	jersey	\N
1083	736	2	sweater	sweater	\N
1084	737	1	bang	bang	\N
1085	738	1	bank	bank	\N
1086	738	2	fund	fund	\N
1087	739	1	illusion	illusion	\N
1088	740	1	nag	nag	\N
1089	741	1	radius	radius	\N
1090	742	1	breathe	breathe	\N
1091	743	1	drunk (inebriated)	drunk	inebriated
1092	744	1	keep (save; retain)	keep	save; retain
1093	744	2	save	save	\N
1094	745	1	anxious	anxious	\N
1095	746	1	fresh	fresh	\N
1096	746	2	raw	raw	\N
1097	747	1	across	across	\N
1098	748	1	shrine	shrine	\N
1099	749	1	neat	neat	\N
1100	750	1	flick	flick	\N
1101	751	1	hungry	hungry	\N
1102	752	1	temper	temper	\N
1103	753	1	treasure	treasure	\N
1104	754	1	meditate	meditate	\N
1105	755	1	messy	messy	\N
1106	756	1	furious	furious	\N
1107	757	1	hang	hang	\N
1108	758	1	glory	glory	\N
1109	759	1	central	central	\N
1110	760	1	bloody	bloody	\N
1111	761	1	make	make	\N
1112	761	2	build	build	\N
1113	761	3	construct	construct	\N
1114	761	4	prepare	prepare	\N
1115	761	5	establish	establish	\N
1116	761	6	induce	induce	\N
1117	761	7	train	train	\N
1118	761	8	rehearse	rehearse	\N
1119	761	9	brace	brace	\N
1120	761	10	evoke	evoke	\N
1121	762	1	have sex	have sex	\N
1122	763	1	boil	boil	\N
1123	764	1	arm	arm	\N
1124	764	2	wing	wing	\N
1125	765	1	branch (tree part)	branch	tree part
1126	766	1	straight	straight	\N
1127	767	1	sigh	sigh	\N
1128	768	1	kit	kit	\N
1129	769	1	everyone	everyone	\N
1130	770	1	rise	rise	\N
1131	771	1	expert	expert	\N
1132	771	2	specialist	specialist	\N
1133	772	1	bra	bra	\N
1134	773	1	lucky	lucky	\N
1135	774	1	blank	blank	\N
1136	774	2	plain	plain	\N
1137	775	1	lever	lever	\N
1138	775	2	pedal	pedal	\N
1139	775	3	knob	knob	\N
1140	776	1	risky	risky	\N
1141	777	1	dangerous	dangerous	\N
1142	778	1	hot	hot	\N
1143	779	1	factory	factory	\N
1144	780	1	paper	paper	\N
1145	780	2	magazine	magazine	\N
1146	780	3	contract	contract	\N
1147	781	1	foil	foil	\N
1148	782	1	comfortable	comfortable	\N
1149	783	1	traffic	traffic	\N
1150	784	1	sword	sword	\N
1151	784	2	blade	blade	\N
1152	785	1	statistic	statistic	\N
1153	786	1	day	day	\N
1154	786	2	date	date	\N
1155	786	3	light	light	\N
1156	786	4	world	world	\N
1157	786	5	earth	earth	\N
1158	787	1	bark	bark	\N
1159	787	2	roar	roar	\N
1160	788	1	hate	hate	\N
1161	788	2	resent	resent	\N
1162	789	1	hate	hate	\N
1163	790	1	mud	mud	\N
1164	790	2	swamp	swamp	\N
1165	791	1	bright	bright	\N
1166	792	1	exist	exist	\N
1167	793	1	less	less	\N
1168	794	1	awful	awful	\N
1169	794	2	terrible	terrible	\N
1170	795	1	scale (skin of reptiles)	scale	skin of reptiles
1171	796	1	devote	devote	\N
1172	797	1	healthy	healthy	\N
1173	798	1	hug	hug	\N
1174	798	2	embrace	embrace	\N
1175	798	3	cuddle	cuddle	\N
1176	798	4	huddle	huddle	\N
1177	799	1	fashionable	fashionable	\N
1178	800	1	like	like	\N
1179	800	2	love	love	\N
1180	801	1	pandemic	pandemic	\N
1181	802	1	recipe	recipe	\N
1182	803	1	closure	closure	\N
1183	804	1	greedy	greedy	\N
1184	805	1	teenager	teenager	\N
1185	805	2	adolescent	adolescent	\N
1186	806	1	pave	pave	\N
1187	807	1	friendly	friendly	\N
1188	808	1	second (time)	second	time
1189	809	1	filter	filter	\N
1190	810	1	relate	relate	\N
1191	810	2	correlate	correlate	\N
1192	810	3	refer	refer	\N
1193	811	1	relationship	relationship	\N
1194	812	1	urban	urban	\N
1195	813	1	smile	smile	\N
1196	814	1	prophet	prophet	\N
1197	815	1	divorce	divorce	\N
1198	816	1	message	message	\N
1199	816	2	letter (written document)	letter	written document
1200	817	1	detail	detail	\N
1201	818	1	reasonable	reasonable	\N
1202	819	1	combat	combat	\N
1203	820	1	awe	awe	\N
1204	821	1	seven	seven	\N
1205	822	1	hold	hold	\N
1206	822	2	grip	grip	\N
1207	822	3	clutch	clutch	\N
1208	823	1	under	under	\N
1209	823	2	below	below	\N
1210	824	1	write	write	\N
1211	824	2	draw	draw	\N
1212	825	1	drawing	drawing	\N
1213	826	1	author	author	\N
1214	826	2	writer	writer	\N
1215	827	1	welcome	welcome	\N
1216	828	1	servant	servant	\N
1217	828	2	waiter	waiter	\N
1218	829	1	spell	spell	\N
1219	830	1	spelling	spelling	\N
1220	831	1	bicycle	bicycle	\N
1221	832	1	however	however	\N
1222	833	1	golden	golden	\N
1223	834	1	evident	evident	\N
1224	835	1	local	local	\N
1225	836	1	adult	adult	\N
1226	837	1	harmony	harmony	\N
1227	838	1	yet	yet	\N
1228	839	1	heavy	heavy	\N
1229	840	1	blood	blood	\N
1230	840	2	race	race	\N
1231	840	3	ethnicity	ethnicity	\N
1232	841	1	bleed	bleed	\N
1233	842	1	confident	confident	\N
1234	843	1	east	east	\N
1235	844	1	science	science	\N
1236	845	1	geography	geography	\N
1237	846	1	astronomy	astronomy	\N
1238	847	1	psychology	psychology	\N
1239	848	1	psychologist	psychologist	\N
1240	849	1	scientist	scientist	\N
1241	850	1	ass	ass	\N
1242	851	1	dirty	dirty	\N
1243	852	1	sexual	sexual	\N
1244	853	1	homosexual	homosexual	\N
1245	854	1	young	young	\N
1246	855	1	painful	painful	\N
1247	856	1	proud	proud	\N
1248	857	1	expensive	expensive	\N
1249	858	1	by (agent performing an action)	by	agent performing an action
1250	858	2	by (author or creator)	by	author or creator
1251	859	1	him	him	\N
1252	859	2	it (m.)	it	m.
1253	860	1	her	her	\N
1254	861	1	offer	offer	\N
1255	862	1	float	float	\N
1256	862	2	skim	skim	\N
1257	863	1	affiliate	affiliate	\N
1258	864	1	bounce	bounce	\N
1259	865	1	archipelago	archipelago	\N
1260	866	1	offer	offer	\N
1261	867	1	shoulder	shoulder	\N
1262	868	1	reap	reap	\N
1263	868	2	plow	plow	\N
1264	869	1	nominate	nominate	\N
1265	870	1	taste	taste	\N
1266	871	1	banner	banner	\N
1267	872	1	muscle	muscle	\N
1268	873	1	surgery	surgery	\N
1269	874	1	stubborn	stubborn	\N
1270	875	1	graze (feed on)	graze	feed on
1271	876	1	tongue	tongue	\N
1272	876	2	language	language	\N
1273	876	3	dialect	dialect	\N
1274	877	1	prevent	prevent	\N
1275	878	1	devil	devil	\N
1276	879	1	shirt	shirt	\N
1277	879	2	blouse	blouse	\N
1278	879	3	top (clothing)	top	clothing
1279	880	1	rude	rude	\N
1280	880	2	crude	crude	\N
1281	880	3	vulgar	vulgar	\N
1282	881	1	student	student	\N
1283	882	1	spice	spice	\N
1284	883	1	mumble	mumble	\N
1285	884	1	rubble	rubble	\N
1286	884	2	debris	debris	\N
1287	885	1	fruit	fruit	\N
1288	885	2	seed	seed	\N
1289	885	3	grain	grain	\N
1290	885	4	cereal	cereal	\N
1291	886	1	separate	separate	\N
1292	886	2	divide	divide	\N
1293	886	3	isolate	isolate	\N
1294	886	4	segregate	segregate	\N
1295	887	1	laugh	laugh	\N
1296	887	2	chuckle	chuckle	\N
1297	887	3	giggle	giggle	\N
1298	888	1	laugh	laugh	\N
1299	889	1	bead	bead	\N
1300	890	1	sister	sister	\N
1301	891	1	turn on	turn on	\N
1302	892	1	film	film	\N
1303	893	1	trivia	trivia	\N
1304	894	1	discover	discover	\N
1305	895	1	work (be employed)	work	be employed
1306	895	2	work (toil)	work	toil
1307	896	1	work	work	\N
1308	897	1	build	build	\N
1309	897	2	construct	construct	\N
1310	897	3	erect	erect	\N
1311	897	4	produce (manufacture)	produce	manufacture
1312	898	1	product (item made)	product	item made
1313	899	1	building	building	\N
1314	900	1	burn	burn	\N
1315	900	2	cook (heat food)	cook	heat food
1316	900	3	simmer	simmer	\N
1317	901	1	hover	hover	\N
1318	902	1	most	most	\N
1319	903	1	she	she	\N
1320	903	2	it (f.)	it	f.
1321	904	1	grow	grow	\N
1322	904	2	evolve	evolve	\N
1323	904	3	flourish	flourish	\N
1324	905	1	also	also	\N
1325	905	2	as well	as well	\N
1326	906	1	pig	pig	\N
1327	906	2	pork	pork	\N
1328	907	1	canal	canal	\N
1329	907	2	trench	trench	\N
1330	908	1	exaggerate	exaggerate	\N
1331	909	1	crew	crew	\N
1332	910	1	dwarf	dwarf	\N
1333	911	1	raid	raid	\N
1334	912	1	tag	tag	\N
1335	913	1	nothing	nothing	\N
1336	914	1	scarce	scarce	\N
1337	915	1	husband	husband	\N
1338	916	1	survey	survey	\N
1339	917	1	favor	favor	\N
1340	918	1	release	release	\N
1341	918	2	let go	let go	\N
1342	918	3	let out	let out	\N
1343	918	4	dismiss	dismiss	\N
1344	919	1	steam	steam	\N
1345	920	1	show off	show off	\N
1346	921	1	offspring	offspring	\N
1347	922	1	why	why	\N
1348	923	1	cheer	cheer	\N
1349	924	1	absent	absent	\N
1350	925	1	bow (weapon)	bow	weapon
1351	926	1	knot	knot	\N
1352	927	1	metro	metro	\N
1353	928	1	organ	organ	\N
1354	929	1	try (attempt)	try	attempt
1355	929	2	attempt	attempt	\N
1356	930	1	comply	comply	\N
1357	930	2	conform	conform	\N
1358	931	1	footpath	footpath	\N
1359	931	2	sidewalk	sidewalk	\N
1360	932	1	that	that	\N
1361	933	1	sling	sling	\N
1362	934	1	complement	complement	\N
1363	935	1	successful	successful	\N
1364	936	1	vegetable	vegetable	\N
1365	937	1	revise	revise	\N
1366	937	2	amend	amend	\N
1367	938	1	grocer	grocer	\N
1368	939	1	reward	reward	\N
1369	939	2	award	award	\N
1370	939	3	prize	prize	\N
1371	939	4	medal	medal	\N
1372	939	5	trophy	trophy	\N
1373	939	6	souvenir	souvenir	\N
1374	940	1	attack	attack	\N
1375	941	1	thrust	thrust	\N
1376	942	1	single	single	\N
1377	943	1	sign	sign	\N
1378	944	1	skeleton	skeleton	\N
1379	944	2	hull	hull	\N
1380	944	3	carcass	carcass	\N
1381	945	1	person	person	\N
1382	946	1	personal	personal	\N
1383	947	1	wire	wire	\N
1384	948	1	last (only remaining)	last	only remaining
1385	949	1	deteriorate	deteriorate	\N
1386	950	1	apartment	apartment	\N
1387	951	1	square	square	\N
1388	951	2	cube	cube	\N
1389	952	1	vibrate	vibrate	\N
1390	952	2	shiver	shiver	\N
1391	953	1	mammal	mammal	\N
1392	954	1	cement	cement	\N
1393	955	1	revolution	revolution	\N
1394	956	1	strong	strong	\N
1395	956	2	tough	tough	\N
1396	956	3	sturdy	sturdy	\N
1397	956	4	robust	robust	\N
1398	957	1	gasp	gasp	\N
1399	957	2	pant	pant	\N
1400	958	1	sound	sound	\N
1401	959	1	exercise	exercise	\N
1402	959	2	train	train	\N
1403	960	1	parcel	parcel	\N
1404	960	2	package	package	\N
1405	960	3	bundle	bundle	\N
1406	961	1	sap	sap	\N
1407	961	2	glue	glue	\N
1408	961	3	paste	paste	\N
1409	961	4	cement	cement	\N
1410	962	1	aim	aim	\N
1411	963	1	tread	tread	\N
1412	963	2	step on	step on	\N
1413	964	1	defecate	defecate	\N
1414	965	1	significant	significant	\N
1415	966	1	secure	secure	\N
1416	967	1	insurance	insurance	\N
1417	968	1	battle	battle	\N
1418	969	1	ghost	ghost	\N
1419	969	2	spirit	spirit	\N
1420	970	1	reversal	reversal	\N
1421	971	1	reverse	reverse	\N
1422	972	1	hit	hit	\N
1423	972	2	beat (strike)	beat	strike
1424	972	3	punch	punch	\N
1425	972	4	slap	slap	\N
1426	973	1	fuel	fuel	\N
1427	974	1	crunch	crunch	\N
1428	975	1	common	common	\N
1429	975	2	normal	normal	\N
1430	975	3	regular	regular	\N
1431	976	1	assault	assault	\N
1432	977	1	devise	devise	\N
1433	977	2	come up with	come up with	\N
1434	978	1	now	now	\N
1435	979	1	lead	lead	\N
1436	980	1	fire	fire	\N
1437	981	1	travel	travel	\N
1438	982	1	tourist	tourist	\N
1439	983	1	handcuff	handcuff	\N
1440	984	1	citadel	citadel	\N
1441	985	1	save (put aside)	save	put aside
1442	985	2	rescue	rescue	\N
1443	986	1	puddle	puddle	\N
1444	987	1	manual	manual	\N
1445	988	1	surpass	surpass	\N
1446	989	1	great (excellent)	great	excellent
1447	989	2	awesome	awesome	\N
1448	990	1	chaos	chaos	\N
1449	991	1	depend	depend	\N
1450	991	2	rely on	rely on	\N
1451	992	1	market	market	\N
1452	993	1	venom	venom	\N
1453	994	1	rat	rat	\N
1454	995	1	letter (written document)	letter	written document
1455	996	1	wood	wood	\N
1456	996	2	pole	pole	\N
1457	996	3	stick	stick	\N
1458	996	4	beam	beam	\N
1459	997	1	axe	axe	\N
1460	998	1	apron	apron	\N
1461	999	1	therapy	therapy	\N
1462	999	2	remedy	remedy	\N
1463	1000	1	river	river	\N
1464	1000	2	stream	stream	\N
1465	1000	3	creek	creek	\N
1466	1001	1	glacier	glacier	\N
1467	1002	1	avert	avert	\N
1468	1003	1	arrive	arrive	\N
1469	1004	1	strawberry	strawberry	\N
1470	1005	1	human	human	\N
1471	1006	1	easy	easy	\N
1472	1007	1	dragon	dragon	\N
1473	1008	1	remember	remember	\N
1474	1008	2	recognize	recognize	\N
1475	1009	1	frame	frame	\N
1476	1009	2	hull	hull	\N
1477	1010	1	state (province; country)	state	province; country
1478	1011	1	thief	thief	\N
1479	1012	1	elaborate	elaborate	\N
1480	1013	1	saddle	saddle	\N
1481	1014	1	calendar	calendar	\N
1482	1014	2	schedule	schedule	\N
1483	1015	1	set	set	\N
1484	1016	1	marathon	marathon	\N
1485	1017	1	exotic	exotic	\N
1486	1018	1	like	like	\N
1487	1019	1	wit	wit	\N
1488	1020	1	cork	cork	\N
1489	1020	2	plug	plug	\N
1490	1021	1	spread	spread	\N
1491	1022	1	foster	foster	\N
1492	1022	2	adopt	adopt	\N
1493	1023	1	crab	crab	\N
1494	1024	1	version	version	\N
1495	1025	1	room (of house)	room	of house
1496	1026	1	sober	sober	\N
1497	1027	1	series	series	\N
1498	1028	1	pillow	pillow	\N
1499	1028	2	breast (slang)	breast	slang
1500	1029	1	agriculture	agriculture	\N
1501	1030	1	land	land	\N
1502	1030	2	country (rural area)	country	rural area
1503	1031	1	fine (okay)	fine	okay
1504	1032	1	lettuce	lettuce	\N
1505	1033	1	medium	medium	\N
1506	1034	1	distant	distant	\N
1507	1035	1	bench	bench	\N
1508	1036	1	contain	contain	\N
1509	1036	2	include	include	\N
1510	1036	3	involve	involve	\N
1511	1036	4	entail	entail	\N
1512	1036	5	incorporate	incorporate	\N
1513	1037	1	container	container	\N
1514	1038	1	live	live	\N
1515	1039	1	express	express	\N
1516	1040	1	formal	formal	\N
1517	1041	1	explain	explain	\N
1518	1041	2	discuss	discuss	\N
1519	1042	1	sell	sell	\N
1520	1043	1	sale	sale	\N
1521	1044	1	vendor	vendor	\N
1522	1045	1	so	so	\N
1523	1045	2	very	very	\N
1524	1045	3	really	really	\N
1525	1045	4	quite	quite	\N
1526	1045	5	rather	rather	\N
1527	1046	1	somewhat	somewhat	\N
1528	1046	2	fairly	fairly	\N
1529	1046	3	pretty	pretty	\N
1530	1046	4	quite	quite	\N
1531	1047	1	refine	refine	\N
1532	1048	1	jealous	jealous	\N
1533	1049	1	several	several	\N
1534	1050	1	accept	accept	\N
1535	1051	1	squirrel	squirrel	\N
1536	1052	1	up	up	\N
1537	1053	1	up	up	\N
1538	1054	1	number	number	\N
1539	1055	1	prince	prince	\N
1540	1056	1	dew	dew	\N
1541	1057	1	skid	skid	\N
1542	1058	1	upset	upset	\N
1543	1058	2	disrupt	disrupt	\N
1544	1059	1	tin	tin	\N
1545	1060	1	plaque	plaque	\N
1546	1061	1	lethal	lethal	\N
1547	1061	2	fatal	fatal	\N
1548	1062	1	window	window	\N
1549	1062	2	view	view	\N
1550	1062	3	opinion	opinion	\N
1551	1063	1	leave (let remain)	leave	let remain
1552	1063	2	let	let	\N
1553	1064	1	alcohol	alcohol	\N
1554	1065	1	house	house	\N
1555	1065	2	tribe	tribe	\N
1556	1066	1	court (of law)	court	of law
1557	1067	1	brothel	brothel	\N
1558	1068	1	mansion	mansion	\N
1559	1069	1	fossil	fossil	\N
1560	1070	1	bring	bring	\N
1561	1070	2	fetch	fetch	\N
1562	1070	3	deliver	deliver	\N
1563	1070	4	carry	carry	\N
1564	1070	5	deposit	deposit	\N
1565	1070	6	transfer	transfer	\N
1566	1071	1	well	well	\N
1567	1071	2	reservoir	reservoir	\N
1568	1072	1	company	company	\N
1569	1073	1	accompany	accompany	\N
1570	1074	1	rape	rape	\N
1571	1075	1	circulate	circulate	\N
1572	1076	1	fear	fear	\N
1573	1077	1	oppress	oppress	\N
1574	1078	1	score	score	\N
1575	1079	1	berry	berry	\N
1576	1079	2	bean	bean	\N
1577	1080	1	trauma	trauma	\N
1578	1081	1	punish	punish	\N
1579	1081	2	torture	torture	\N
1580	1081	3	violate	violate	\N
1581	1082	1	early	early	\N
1582	1083	1	cloud	cloud	\N
1583	1083	2	mist	mist	\N
1584	1084	1	text	text	\N
1585	1084	2	prose	prose	\N
1586	1085	1	moan	moan	\N
1587	1086	1	eat	eat	\N
1588	1087	1	symbol	symbol	\N
1589	1087	2	flag	flag	\N
1590	1088	1	scarf	scarf	\N
1591	1089	1	false	false	\N
1592	1089	2	fake	fake	\N
1593	1090	1	blink	blink	\N
1594	1091	1	visit	visit	\N
1595	1092	1	visitor	visitor	\N
1596	1093	1	cheek	cheek	\N
1597	1094	1	summary	summary	\N
1598	1095	1	penetrate	penetrate	\N
1599	1096	1	almost	almost	\N
1600	1097	1	bedroom	bedroom	\N
1601	1098	1	devastate	devastate	\N
1602	1099	1	starve	starve	\N
1603	1100	1	proverb	proverb	\N
1604	1101	1	be (located)	be	located
1605	1101	2	stay	stay	\N
1606	1102	1	flour	flour	\N
1607	1103	1	mood	mood	\N
1608	1104	1	secret	secret	\N
1609	1105	1	tool	tool	\N
1610	1105	2	appliance	appliance	\N
1611	1105	3	weapon	weapon	\N
1612	1105	4	machine	machine	\N
1613	1105	5	fixture	fixture	\N
1614	1106	1	rodent	rodent	\N
1615	1107	1	process	process	\N
1616	1107	2	procedure	procedure	\N
1617	1108	1	business	business	\N
1618	1109	1	reverse	reverse	\N
1619	1110	1	curve	curve	\N
1620	1111	1	nephew	nephew	\N
1621	1112	1	result	result	\N
1622	1112	2	outcome	outcome	\N
1623	1113	1	sore	sore	\N
1624	1114	1	cynic	cynic	\N
1625	1115	1	can	can	\N
1626	1116	1	annoy	annoy	\N
1627	1116	2	bother	bother	\N
1628	1116	3	agitate	agitate	\N
1629	1116	4	exacerbate	exacerbate	\N
1630	1117	1	rope	rope	\N
1631	1118	1	dart	dart	\N
1632	1119	1	cooperate	cooperate	\N
1633	1119	2	collaborate	collaborate	\N
1634	1120	1	conference	conference	\N
1635	1121	1	inhabit	inhabit	\N
1636	1122	1	enemy	enemy	\N
1637	1123	1	concrete	concrete	\N
1638	1123	2	pavement	pavement	\N
1639	1124	1	diamond	diamond	\N
1640	1125	1	wound	wound	\N
1641	1125	2	trauma	trauma	\N
1642	1125	3	scar	scar	\N
1643	1126	1	sea	sea	\N
1644	1127	1	white	white	\N
1645	1127	2	blank	blank	\N
1646	1128	1	doctor	doctor	\N
1647	1129	1	dentist	dentist	\N
1648	1130	1	ear	ear	\N
1649	1131	1	province	province	\N
1650	1132	1	dangle	dangle	\N
1651	1133	1	foreign	foreign	\N
1652	1134	1	estimate	estimate	\N
1653	1135	1	zombie	zombie	\N
1654	1136	1	pick	pick	\N
1655	1137	1	boulder	boulder	\N
1656	1137	2	stone	stone	\N
1657	1137	3	slab	slab	\N
1658	1138	1	goodbye	goodbye	\N
1659	1139	1	deputy	deputy	\N
1660	1140	1	phone	phone	\N
1661	1141	1	your (pl)	your	pl
1662	1142	1	century	century	\N
1663	1143	1	segregate	segregate	\N
1664	1143	2	discriminate	discriminate	\N
1665	1144	1	path	path	\N
1666	1144	2	track	track	\N
1667	1144	3	avenue	avenue	\N
1668	1144	4	direction (way)	direction	way
1669	1145	1	louse	louse	\N
1670	1146	1	drop	drop	\N
1671	1147	1	fraud	fraud	\N
1672	1147	2	hoax	hoax	\N
1673	1148	1	deserve	deserve	\N
1674	1149	1	impulse	impulse	\N
1675	1150	1	general	general	\N
1676	1150	2	generic	generic	\N
1677	1151	1	reflect	reflect	\N
1678	1152	1	accident	accident	\N
1679	1153	1	dash	dash	\N
1680	1154	1	green	green	\N
1681	1154	2	sick	sick	\N
1682	1155	1	certain	certain	\N
1683	1155	2	sure	sure	\N
1684	1156	1	certainly	certainly	\N
1685	1157	1	suppress	suppress	\N
1686	1157	2	squash	squash	\N
1687	1158	1	cool (slightly cold)	cool	slightly cold
1688	1159	1	opposite	opposite	\N
1689	1160	1	than	than	\N
1690	1161	1	flavor	flavor	\N
1691	1162	1	tomorrow	tomorrow	\N
1692	1163	1	two	two	\N
1693	1164	1	champion	champion	\N
1694	1165	1	gap	gap	\N
1695	1166	1	embarrass	embarrass	\N
1696	1166	2	humiliate	humiliate	\N
1697	1167	1	but	but	\N
1698	1168	1	until	until	\N
1699	1169	1	manual	manual	\N
1700	1170	1	star	star	\N
1701	1171	1	concentrate	concentrate	\N
1702	1171	2	focus	focus	\N
1703	1172	1	chicken	chicken	\N
1704	1172	2	fowl	fowl	\N
1705	1172	3	poultry	poultry	\N
1706	1173	1	base	base	\N
1707	1173	2	ground	ground	\N
1708	1174	1	I	i	\N
1709	1175	1	differ	differ	\N
1710	1176	1	pink	pink	\N
1711	1177	1	will	will	\N
1712	1178	1	generate	generate	\N
1713	1179	1	my	my	\N
1714	1180	1	line	line	\N
1715	1181	1	passion	passion	\N
1716	1182	1	abuse	abuse	\N
1717	1183	1	abuse	abuse	\N
1718	1184	1	lack	lack	\N
1719	1185	1	ceremony	ceremony	\N
1720	1186	1	launch	launch	\N
1721	1186	2	cast	cast	\N
1722	1186	3	embark	embark	\N
1723	1187	1	dance	dance	\N
1724	1188	1	dancer	dancer	\N
1725	1189	1	spank	spank	\N
1726	1190	1	drown	drown	\N
1727	1190	2	drench	drench	\N
1728	1190	3	saturate	saturate	\N
1729	1191	1	elbow	elbow	\N
1730	1192	1	poor	poor	\N
1731	1192	2	weak	weak	\N
1732	1192	3	sick	sick	\N
1733	1192	4	fragile	fragile	\N
1734	1193	1	store	store	\N
1735	1193	2	shop	shop	\N
1736	1193	3	salon	salon	\N
1737	1193	4	office	office	\N
1738	1194	1	vacant	vacant	\N
1739	1195	1	bird	bird	\N
1740	1196	1	ship	ship	\N
1741	1197	1	when	when	\N
1742	1198	1	vulture	vulture	\N
1743	1199	1	mat	mat	\N
1744	1199	2	rug	rug	\N
1745	1200	1	admit	admit	\N
1746	1200	2	confess	confess	\N
1747	1200	3	affirm	affirm	\N
1748	1201	1	collect	collect	\N
1749	1201	2	congregate	congregate	\N
1750	1202	1	boy	boy	\N
1751	1203	1	yes	yes	\N
1752	1204	1	belly	belly	\N
1753	1205	1	paragraph	paragraph	\N
1754	1206	1	someone	someone	\N
1755	1206	2	somebody	somebody	\N
1756	1207	1	same	same	\N
1757	1208	1	masturbate	masturbate	\N
1758	1209	1	study	study	\N
1759	1209	2	examine	examine	\N
1760	1210	1	toast	toast	\N
1761	1211	1	know (a fact)	know	a fact
1762	1211	2	know (be acquainted with)	know	be acquainted with
1763	1212	1	knowledge	knowledge	\N
1764	1213	1	trade	trade	\N
1765	1214	1	trader	trader	\N
1766	1215	1	sudden	sudden	\N
1767	1215	2	abrupt	abrupt	\N
1768	1216	1	suddenly	suddenly	\N
1769	1217	1	cost	cost	\N
1770	1218	1	ramp	ramp	\N
1771	1219	1	million	million	\N
1772	1220	1	oasis	oasis	\N
1773	1221	1	receipt	receipt	\N
1774	1222	1	betray	betray	\N
1775	1223	1	spouse	spouse	\N
1776	1224	1	nevertheless	nevertheless	\N
1777	1224	2	regardless	regardless	\N
1778	1224	3	even though	even though	\N
1779	1225	1	with (accompanied by)	with	accompanied by
1780	1226	1	stew	stew	\N
1781	1227	1	charm	charm	\N
1782	1228	1	destiny	destiny	\N
1783	1228	2	fate	fate	\N
1784	1229	1	relevant	relevant	\N
1785	1230	1	cool (fashionable)	cool	fashionable
1786	1231	1	cloth	cloth	\N
1787	1231	2	fabric	fabric	\N
1788	1231	3	textile	textile	\N
1789	1231	4	rag	rag	\N
1790	1231	5	napkin	napkin	\N
1791	1232	1	respond	respond	\N
1792	1232	2	answer	answer	\N
1793	1232	3	reply	reply	\N
1794	1233	1	answer	answer	\N
1795	1234	1	previous	previous	\N
1796	1235	1	previously	previously	\N
1797	1236	1	bid	bid	\N
1798	1237	1	from	from	\N
1799	1238	1	settle	settle	\N
1800	1239	1	teach	teach	\N
1801	1239	2	instruct	instruct	\N
1802	1239	3	educate	educate	\N
1803	1239	4	coach	coach	\N
1804	1239	5	explain	explain	\N
1805	1239	6	train	train	\N
1806	1240	1	witch	witch	\N
1807	1241	1	premise	premise	\N
1808	1241	2	thesis	thesis	\N
1809	1242	1	soldier	soldier	\N
1810	1242	2	veteran	veteran	\N
1811	1243	1	mind	mind	\N
1812	1244	1	crazy	crazy	\N
1813	1244	2	insane	insane	\N
1814	1245	1	demise	demise	\N
1815	1246	1	squeeze	squeeze	\N
1816	1246	2	clutch	clutch	\N
1817	1247	1	twilight	twilight	\N
1818	1248	1	biology	biology	\N
1819	1249	1	sentence	sentence	\N
1820	1249	2	punish	punish	\N
1821	1250	1	this	this	\N
1822	1251	1	this	this	\N
1823	1252	1	bastard	bastard	\N
1824	1253	1	architecture	architecture	\N
1825	1254	1	pyramid	pyramid	\N
1826	1255	1	versus	versus	\N
1827	1256	1	diameter	diameter	\N
1828	1257	1	in	in	\N
1829	1257	2	within	within	\N
1830	1257	3	into	into	\N
1831	1258	1	committee	committee	\N
1832	1258	2	tribunal	tribunal	\N
1833	1259	1	contribute	contribute	\N
1834	1260	1	muffle	muffle	\N
1835	1261	1	piece	piece	\N
1836	1261	2	member	member	\N
1837	1261	3	item	item	\N
1838	1261	4	segment	segment	\N
1839	1262	1	citizen	citizen	\N
1840	1263	1	scar	scar	\N
1841	1264	1	earn	earn	\N
1842	1265	1	stroke	stroke	\N
1843	1266	1	loud	loud	\N
1844	1266	2	noisy	noisy	\N
1845	1267	1	murmur	murmur	\N
1846	1267	2	hum	hum	\N
1847	1268	1	forest	forest	\N
1848	1268	2	jungle	jungle	\N
1849	1269	1	tell	tell	\N
1850	1269	2	speak	speak	\N
1851	1269	3	state	state	\N
1852	1269	4	declare	declare	\N
1853	1269	5	mention	mention	\N
1854	1270	1	volcano	volcano	\N
1855	1271	1	novice	novice	\N
1856	1271	2	rookie	rookie	\N
1857	1272	1	lamb	lamb	\N
1858	1272	2	victim	victim	\N
1859	1273	1	citadel	citadel	\N
1860	1274	1	magnet	magnet	\N
1861	1275	1	craft	craft	\N
1862	1276	1	hike	hike	\N
1863	1277	1	negotiate	negotiate	\N
1864	1278	1	cliff	cliff	\N
1865	1279	1	figure	figure	\N
1866	1280	1	that	that	\N
1867	1281	1	erode	erode	\N
1868	1282	1	best	best	\N
1869	1283	1	hair (of body)	hair	of body
1870	1283	2	fur	fur	\N
1871	1284	1	canopy	canopy	\N
1872	1285	1	hammer	hammer	\N
1873	1286	1	understand	understand	\N
1874	1286	2	realize	realize	\N
1875	1287	1	galaxy	galaxy	\N
1876	1288	1	sympathy	sympathy	\N
1877	1288	2	empathy	empathy	\N
1878	1289	1	needle	needle	\N
1879	1290	1	garment	garment	\N
1880	1291	1	temperature	temperature	\N
1881	1292	1	clarify	clarify	\N
1882	1293	1	free	free	\N
1883	1294	1	back (of body)	back	of body
1884	1294	2	back (reverse side)	back	reverse side
1885	1295	1	memoir	memoir	\N
1886	1296	1	sentence	sentence	\N
1887	1297	1	moment	moment	\N
1888	1298	1	orchard	orchard	\N
1889	1298	2	plantation	plantation	\N
1890	1299	1	compliment	compliment	\N
1891	1300	1	four	four	\N
1892	1301	1	swirl	swirl	\N
1893	1302	1	ignore	ignore	\N
1894	1302	2	neglect	neglect	\N
1895	1302	3	overlook	overlook	\N
1896	1303	1	double	double	\N
1897	1304	1	rose	rose	\N
1898	1305	1	apparatus	apparatus	\N
1899	1306	1	acronym	acronym	\N
1900	1307	1	luck	luck	\N
1901	1308	1	cheese	cheese	\N
1902	1309	1	convict	convict	\N
1903	1310	1	such	such	\N
1904	1311	1	only	only	\N
1905	1311	2	merely	merely	\N
1906	1311	3	hardly	hardly	\N
1907	1312	1	chime	chime	\N
1908	1313	1	more	more	\N
1909	1314	1	stock	stock	\N
1910	1315	1	matter	matter	\N
1911	1316	1	peel	peel	\N
1912	1317	1	gain	gain	\N
1913	1317	2	earn	earn	\N
1914	1318	1	vomit	vomit	\N
1915	1319	1	attend	attend	\N
1916	1319	2	date	date	\N
1917	1319	3	go out	go out	\N
1918	1319	4	show up	show up	\N
1919	1320	1	care	care	\N
1920	1321	1	care	care	\N
1921	1322	1	careful	careful	\N
1922	1323	1	bear	bear	\N
1923	1324	1	tribute	tribute	\N
1924	1325	1	sustain	sustain	\N
1925	1325	2	survive	survive	\N
1926	1326	1	lava	lava	\N
1927	1327	1	woman	woman	\N
1928	1327	2	wife	wife	\N
1929	1327	3	mother	mother	\N
1930	1328	1	fragile	fragile	\N
1931	1329	1	skilled	skilled	\N
1932	1330	1	about	about	\N
1933	1330	2	concerning	concerning	\N
1934	1330	3	regarding	regarding	\N
1935	1331	1	flag	flag	\N
1936	1332	1	appeal	appeal	\N
1937	1333	1	hay	hay	\N
1938	1334	1	bad	bad	\N
1939	1334	2	evil	evil	\N
1940	1335	1	for (in favor of)	for	in favor of
1941	1336	1	danger	danger	\N
1942	1336	2	risk	risk	\N
1943	1336	3	threat	threat	\N
1944	1337	1	population	population	\N
1945	1338	1	populate	populate	\N
1946	1339	1	start	start	\N
1947	1339	2	begin	begin	\N
1948	1340	1	niece	niece	\N
1949	1341	1	hour	hour	\N
1950	1342	1	heat	heat	\N
1951	1343	1	win	win	\N
1952	1344	1	splash	splash	\N
1953	1345	1	thin (slender)	thin	slender
1954	1345	2	slim	slim	\N
1955	1346	1	string	string	\N
1956	1347	1	hollow	hollow	\N
1957	1348	1	fog	fog	\N
1958	1349	1	abolish	abolish	\N
1959	1350	1	alone	alone	\N
1960	1351	1	need (require)	need	require
1961	1351	2	need (lack)	need	lack
1962	1352	1	need	need	\N
1963	1353	1	bone	bone	\N
1964	1354	1	apology	apology	\N
1965	1355	1	father	father	\N
1966	1356	1	vehicle	vehicle	\N
1967	1357	1	comment	comment	\N
1968	1358	1	vision	vision	\N
1969	1359	1	without	without	\N
1970	1360	1	quiet	quiet	\N
1971	1360	2	calm	calm	\N
1972	1360	3	patient	patient	\N
1973	1360	4	shy	shy	\N
1974	1360	5	reluctant	reluctant	\N
1975	1361	1	have	have	\N
1976	1361	2	take	take	\N
1977	1361	3	receive	receive	\N
1978	1361	4	capture	capture	\N
1979	1361	5	collect	collect	\N
1980	1361	6	carry	carry	\N
1981	1361	7	seize	seize	\N
1982	1361	8	understand	understand	\N
1983	1361	9	eat	eat	\N
1984	1361	10	remove	remove	\N
1985	1361	11	take out	take out	\N
1986	1361	12	deprive	deprive	\N
1987	1361	13	take away	take away	\N
1988	1361	14	must	must	\N
1989	1361	15	have to	have to	\N
1990	1361	16	possess	possess	\N
1991	1361	17	comprehend	comprehend	\N
1992	1361	18	fathom	fathom	\N
1993	1361	19	grasp	grasp	\N
1994	1361	20	include	include	\N
1995	1361	21	gather	gather	\N
1996	1361	22	clutch	clutch	\N
1997	1361	23	grip	grip	\N
1998	1361	24	deposit	deposit	\N
1999	1361	25	expel	expel	\N
2000	1361	26	evacuate	evacuate	\N
2001	1361	27	accumulate	accumulate	\N
2002	1361	28	compile	compile	\N
2003	1361	29	huddle	huddle	\N
2004	1362	1	basic	basic	\N
2005	1363	1	smell (sense with nose)	smell	sense with nose
2006	1364	1	group	group	\N
2007	1364	2	crowd	crowd	\N
2008	1364	3	party	party	\N
2009	1365	1	invent	invent	\N
2010	1366	1	interfere	interfere	\N
2011	1367	1	peasant	peasant	\N
2012	1368	1	bat (winged mammal)	bat	winged mammal
2013	1369	1	state	state	\N
2014	1369	2	declare	declare	\N
2015	1369	3	say	say	\N
2016	1370	1	corpse	corpse	\N
2017	1370	2	carcass	carcass	\N
2018	1371	1	shoot	shoot	\N
2019	1371	2	fire (detonate weapon)	fire	detonate weapon
2020	1371	3	hurl	hurl	\N
2021	1372	1	hurt	hurt	\N
2022	1372	2	injure	injure	\N
2023	1373	1	wreck	wreck	\N
2024	1373	2	ruin	ruin	\N
2025	1373	3	spoil	spoil	\N
2026	1374	1	duck	duck	\N
2027	1375	1	pollute	pollute	\N
2028	1375	2	infect	infect	\N
2029	1375	3	contaminate	contaminate	\N
2030	1376	1	infection	infection	\N
2031	1377	1	diet	diet	\N
2032	1378	1	add	add	\N
2033	1378	2	inject	inject	\N
2034	1378	3	implant	implant	\N
2035	1378	4	embed	embed	\N
2036	1379	1	claim	claim	\N
2037	1379	2	allege	allege	\N
2038	1380	1	mule	mule	\N
2039	1381	1	granite	granite	\N
2040	1382	1	chord	chord	\N
2041	1383	1	expression (facial)	expression	facial
2042	1384	1	possible	possible	\N
2043	1384	2	plausible	plausible	\N
2044	1385	1	armor	armor	\N
2045	1386	1	fan	fan	\N
2046	1387	1	ride	ride	\N
2047	1388	1	harvest	harvest	\N
2048	1389	1	benefit	benefit	\N
2049	1389	2	profit	profit	\N
2050	1390	1	fast	fast	\N
2051	1390	2	smart	smart	\N
2052	1390	3	intelligent	intelligent	\N
2053	1390	4	quick	quick	\N
2054	1391	1	quickly	quickly	\N
2055	1392	1	next	next	\N
2056	1393	1	certify	certify	\N
2057	1394	1	certificate	certificate	\N
2058	1395	1	planet	planet	\N
2059	1396	1	ledge	ledge	\N
2060	1397	1	riot	riot	\N
2061	1398	1	wage	wage	\N
2062	1398	2	salary	salary	\N
2063	1399	1	sheep	sheep	\N
2064	1400	1	grab	grab	\N
2065	1400	2	clutch	clutch	\N
2066	1400	3	grasp	grasp	\N
2067	1401	1	abundant	abundant	\N
2068	1401	2	lush	lush	\N
2069	1402	1	bracket	bracket	\N
2070	1403	1	argue	argue	\N
2071	1403	2	testify	testify	\N
2072	1404	1	part	part	\N
2073	1404	2	portion	portion	\N
2074	1405	1	past	past	\N
2075	1406	1	circus	circus	\N
2076	1407	1	show (performance)	show	performance
2077	1407	2	play (stage play)	play	stage play
2078	1408	1	ceiling	ceiling	\N
2079	1409	1	extreme	extreme	\N
2080	1409	2	intense	intense	\N
2081	1409	3	severe	severe	\N
2082	1410	1	comfort	comfort	\N
2083	1411	1	media	media	\N
2084	1412	1	direct	direct	\N
2085	1412	2	conduct	conduct	\N
2086	1413	1	weird	weird	\N
2087	1413	2	strange	strange	\N
2088	1413	3	bizarre	bizarre	\N
2089	1413	4	peculiar	peculiar	\N
2090	1414	1	metal	metal	\N
2091	1415	1	clay	clay	\N
2092	1416	1	plant	plant	\N
2093	1416	2	bury	bury	\N
2094	1416	3	embed	embed	\N
2095	1417	1	brush	brush	\N
2096	1417	2	brush (for hair)	brush	for hair
2097	1418	1	memento	memento	\N
2098	1419	1	language	language	\N
2099	1420	1	promote	promote	\N
2100	1421	1	sit	sit	\N
2101	1421	2	sit down	sit down	\N
2102	1422	1	surf	surf	\N
2103	1423	1	mall	mall	\N
2104	1424	1	exclaim	exclaim	\N
2105	1424	2	proclaim	proclaim	\N
2106	1425	1	and	and	\N
2107	1426	1	die	die	\N
2108	1427	1	dead	dead	\N
2109	1428	1	sniff	sniff	\N
2110	1428	2	smell (sense with nose)	smell	sense with nose
2111	1429	1	adapt	adapt	\N
2112	1430	1	any	any	\N
2113	1431	1	meadow	meadow	\N
2114	1431	2	prairie	prairie	\N
2115	1432	1	too	too	\N
2116	1432	2	so	so	\N
2117	1433	1	round	round	\N
2118	1434	1	wait	wait	\N
2119	1434	2	expect	expect	\N
2120	1434	3	pause	pause	\N
2121	1434	4	predict	predict	\N
2122	1434	5	anticipate	anticipate	\N
2123	1434	6	assume	assume	\N
2124	1434	7	presume	presume	\N
2125	1435	1	limit	limit	\N
2126	1435	2	border	border	\N
2127	1435	3	boundary	boundary	\N
2128	1435	4	perimeter	perimeter	\N
2129	1436	1	bureaucrat	bureaucrat	\N
2130	1437	1	notice	notice	\N
2131	1437	2	recognize	recognize	\N
2132	1438	1	strive	strive	\N
2133	1439	1	band (musical group)	band	musical group
2134	1440	1	could	could	\N
2135	1441	1	vote	vote	\N
2136	1442	1	stab	stab	\N
2137	1442	2	pierce	pierce	\N
2138	1442	3	prick	prick	\N
2139	1443	1	for (the purpose of)	for	the purpose of
2140	1444	1	once	once	\N
2141	1445	1	feed	feed	\N
2142	1446	1	sour	sour	\N
2143	1446	2	bitter	bitter	\N
2144	1447	1	solid	solid	\N
2145	1447	2	sturdy	sturdy	\N
2146	1447	3	compact	compact	\N
2147	1448	1	icon	icon	\N
2148	1449	1	law	law	\N
2149	1450	1	twist	twist	\N
2150	1450	2	wiggle	wiggle	\N
2151	1451	1	fuse	fuse	\N
2152	1452	1	probable	probable	\N
2153	1453	1	probably	probably	\N
2154	1454	1	hole	hole	\N
2155	1454	2	ditch	ditch	\N
2156	1454	3	gap	gap	\N
2157	1454	4	crater	crater	\N
2158	1454	5	cavity	cavity	\N
2159	1454	6	armpit	armpit	\N
2160	1455	1	lawyer	lawyer	\N
2161	1456	1	legal	legal	\N
2162	1457	1	drum	drum	\N
2163	1458	1	fill	fill	\N
2164	1459	1	hear	hear	\N
2165	1460	1	thorn	thorn	\N
2166	1461	1	wild	wild	\N
2167	1462	1	avoid	avoid	\N
2168	1462	2	escape	escape	\N
2169	1463	1	along	along	\N
2299	1553	2	drawer	drawer	\N
2170	1464	1	season (quarter of the year)	season	quarter of the year
2171	1465	1	winter	winter	\N
2172	1466	1	lid	lid	\N
2173	1467	1	eyelid	eyelid	\N
2174	1468	1	autumn	autumn	\N
2175	1469	1	erase	erase	\N
2176	1470	1	prison	prison	\N
2177	1470	2	jail	jail	\N
2178	1471	1	prisoner	prisoner	\N
2179	1472	1	clan	clan	\N
2180	1472	2	kin	kin	\N
2181	1473	1	syrup	syrup	\N
2182	1474	1	son	son	\N
2183	1475	1	plant	plant	\N
2184	1475	2	shrub	shrub	\N
2185	1476	1	lord	lord	\N
2186	1477	1	increase	increase	\N
2187	1477	2	expand	expand	\N
2188	1477	3	extend	extend	\N
2189	1477	4	stretch	stretch	\N
2190	1477	5	exacerbate	exacerbate	\N
2191	1478	1	although	although	\N
2192	1478	2	though	though	\N
2193	1479	1	failure	failure	\N
2194	1480	1	fail	fail	\N
2195	1481	1	unless	unless	\N
2196	1482	1	must	must	\N
2197	1482	2	have to	have to	\N
2198	1483	1	enter	enter	\N
2199	1484	1	suitcase	suitcase	\N
2200	1485	1	walk	walk	\N
2201	1486	1	mold	mold	\N
2202	1487	1	dawn	dawn	\N
2203	1488	1	other	other	\N
2204	1489	1	our	our	\N
2205	1490	1	hell	hell	\N
2206	1491	1	lap	lap	\N
2207	1492	1	horse	horse	\N
2208	1493	1	when	when	\N
2209	1494	1	tax	tax	\N
2210	1494	2	tariff	tariff	\N
2211	1495	1	mural	mural	\N
2212	1496	1	bow (greet)	bow	greet
2213	1497	1	switch	switch	\N
2214	1498	1	coincidence	coincidence	\N
2215	1499	1	sneeze	sneeze	\N
2216	1500	1	basement	basement	\N
2217	1500	2	cellar	cellar	\N
2218	1501	1	whistle	whistle	\N
2219	1502	1	lounge	lounge	\N
2220	1502	2	couch	couch	\N
2221	1502	3	sofa	sofa	\N
2222	1503	1	flirt	flirt	\N
2223	1504	1	flirtatious	flirtatious	\N
2224	1505	1	copper	copper	\N
2225	1505	2	bronze	bronze	\N
2226	1506	1	reptile	reptile	\N
2227	1507	1	massive	massive	\N
2228	1507	2	enormous	enormous	\N
2229	1508	1	pirate	pirate	\N
2230	1509	1	camel	camel	\N
2231	1510	1	emphasize	emphasize	\N
2232	1511	1	transport	transport	\N
2233	1512	1	skip	skip	\N
2234	1512	2	hop	hop	\N
2235	1512	3	skim	skim	\N
2236	1513	1	scratch	scratch	\N
2237	1513	2	scrape	scrape	\N
2238	1513	3	rub	rub	\N
2239	1513	4	scoop	scoop	\N
2240	1514	1	widow	widow	\N
2241	1515	1	light	light	\N
2242	1515	2	illuminate	illuminate	\N
2243	1515	3	shine	shine	\N
2244	1516	1	heritage	heritage	\N
2245	1517	1	carpet	carpet	\N
2246	1518	1	prowl	prowl	\N
2247	1518	2	lurk	lurk	\N
2248	1519	1	animal	animal	\N
2249	1519	2	creature	creature	\N
2250	1520	1	dam	dam	\N
2251	1521	1	opening	opening	\N
2252	1522	1	open	open	\N
2253	1523	1	pumpkin	pumpkin	\N
2254	1524	1	drive	drive	\N
2255	1524	2	steer	steer	\N
2256	1525	1	driver	driver	\N
2257	1526	1	knife	knife	\N
2258	1527	1	with (using)	with	using
2259	1528	1	buy	buy	\N
2260	1528	2	purchase	purchase	\N
2261	1528	3	shop	shop	\N
2262	1529	1	cafe	cafe	\N
2263	1530	1	poison	poison	\N
2264	1531	1	bat (club)	bat	club
2265	1532	1	bargain	bargain	\N
2266	1533	1	violin	violin	\N
2267	1534	1	idiot	idiot	\N
2268	1534	2	fool	fool	\N
2269	1535	1	even	even	\N
2270	1536	1	pan	pan	\N
2271	1536	2	saucepan	saucepan	\N
2272	1537	1	porch	porch	\N
2273	1537	2	veranda	veranda	\N
2274	1537	3	terrace	terrace	\N
2275	1538	1	vague	vague	\N
2276	1538	2	ambiguous	ambiguous	\N
2277	1539	1	turtle	turtle	\N
2278	1540	1	skin	skin	\N
2279	1541	1	summon	summon	\N
2280	1542	1	poise	poise	\N
2281	1543	1	thick	thick	\N
2282	1543	2	fat	fat	\N
2283	1543	3	dense	dense	\N
2284	1544	1	cove	cove	\N
2285	1545	1	default	default	\N
2286	1546	1	overdose	overdose	\N
2287	1547	1	scandal	scandal	\N
2288	1548	1	challenge	challenge	\N
2289	1549	1	give	give	\N
2290	1549	2	donate	donate	\N
2291	1549	3	present	present	\N
2292	1549	4	introduce	introduce	\N
2293	1549	5	supply	supply	\N
2294	1549	6	permit	permit	\N
2295	1550	1	you	you	\N
2296	1551	1	team	team	\N
2297	1552	1	slash	slash	\N
2298	1553	1	cabinet	cabinet	\N
2300	1554	1	should	should	\N
2301	1555	1	complete	complete	\N
2302	1555	2	achieve	achieve	\N
2303	1555	3	accomplish	accomplish	\N
2304	1556	1	stereotype	stereotype	\N
2305	1557	1	inspire	inspire	\N
2306	1557	2	influence	influence	\N
2307	1557	3	arouse	arouse	\N
2308	1557	4	encourage	encourage	\N
2309	1558	1	clear	clear	\N
2310	1558	2	transparent	transparent	\N
2311	1559	1	leaf	leaf	\N
2312	1559	2	sheet	sheet	\N
2313	1559	3	foliage	foliage	\N
2314	1560	1	clearly	clearly	\N
2315	1561	1	gag	gag	\N
2316	1562	1	jelly	jelly	\N
2317	1563	1	bloom	bloom	\N
2318	1563	2	blossom	blossom	\N
2319	1563	3	flourish	flourish	\N
2320	1563	4	sprout	sprout	\N
2321	1564	1	fin (of fish)	fin	of fish
2322	1565	1	sausage	sausage	\N
2323	1566	1	penis	penis	\N
2324	1567	1	dome	dome	\N
2325	1568	1	nowadays	nowadays	\N
2326	1569	1	eye	eye	\N
2327	1570	1	again	again	\N
2328	1571	1	big	big	\N
2329	1571	2	great (very large)	great	very large
2330	1572	1	issue	issue	\N
2331	1572	2	concern	concern	\N
2332	1572	3	problem	problem	\N
2333	1573	1	random	random	\N
2334	1574	1	peek	peek	\N
2335	1575	1	radical	radical	\N
2336	1576	1	minor	minor	\N
2337	1576	2	mere	mere	\N
2338	1576	3	petty	petty	\N
2339	1577	1	fatigue	fatigue	\N
2340	1578	1	over	over	\N
2341	1579	1	oblige	oblige	\N
2342	1579	2	put (cause to be)	put	cause to be
2343	1580	1	corrupt	corrupt	\N
2344	1581	1	amateur	amateur	\N
2345	1581	2	novice	novice	\N
2346	1582	1	total	total	\N
2347	1582	2	sum	sum	\N
2348	1583	1	swing	swing	\N
2349	1583	2	rock (move back and forth)	rock	move back and forth
2350	1583	3	wave (salutation)	wave	salutation
2351	1584	1	slice	slice	\N
2352	1585	1	speculate	speculate	\N
2353	1585	2	wonder	wonder	\N
2354	1586	1	drag	drag	\N
2355	1586	2	tow	tow	\N
2356	1586	3	draw	draw	\N
2357	1587	1	flake	flake	\N
2358	1588	1	maybe	maybe	\N
2359	1588	2	perhaps	perhaps	\N
2360	1589	1	skinny	skinny	\N
2361	1590	1	crumb	crumb	\N
2362	1591	1	price	price	\N
2363	1591	2	fee	fee	\N
2364	1591	3	salary	salary	\N
2365	1592	1	lace	lace	\N
2366	1593	1	wedding	wedding	\N
2367	1594	1	medicine	medicine	\N
2368	1595	1	medical	medical	\N
2369	1596	1	hair (of head)	hair	of head
2370	1596	2	hair (of body)	hair	of body
2371	1597	1	eyelash	eyelash	\N
2372	1598	1	per	per	\N
2373	1598	2	for each	for each	\N
2374	1599	1	gate	gate	\N
2375	1599	2	exit	exit	\N
2376	1599	3	port	port	\N
2377	1600	1	imminent	imminent	\N
2378	1600	2	pending	pending	\N
2379	1601	1	confidential	confidential	\N
2380	1602	1	drift	drift	\N
2381	1602	2	sail	sail	\N
2382	1602	3	navigate	navigate	\N
2383	1603	1	sailor	sailor	\N
2384	1604	1	repeat	repeat	\N
2385	1604	2	replicate	replicate	\N
2386	1605	1	clip	clip	\N
2387	1605	2	snip	snip	\N
2388	1605	3	trim	trim	\N
2389	1606	1	five	five	\N
2390	1607	1	damage	damage	\N
2391	1607	2	impair	impair	\N
2392	1608	1	damage	damage	\N
2393	1609	1	customer	customer	\N
2394	1609	2	patron	patron	\N
2395	1610	1	weapon	weapon	\N
2396	1611	1	frog	frog	\N
2397	1612	1	armory	armory	\N
2398	1613	1	ache	ache	\N
2399	1614	1	crisis	crisis	\N
2400	1614	2	catastrophe	catastrophe	\N
2401	1615	1	run	run	\N
2402	1616	1	runner	runner	\N
2403	1617	1	arrogant	arrogant	\N
2404	1618	1	couple	couple	\N
2405	1619	1	to	to	\N
2406	1619	2	towards	towards	\N
2407	1620	1	oyster	oyster	\N
2408	1621	1	encounter	encounter	\N
2409	1622	1	canyon	canyon	\N
2410	1623	1	move	move	\N
2411	1623	2	come	come	\N
2412	1624	1	graduate	graduate	\N
2413	1625	1	wrinkle	wrinkle	\N
2414	1625	2	crease	crease	\N
2415	1626	1	short	short	\N
2416	1626	2	low	low	\N
2417	1627	1	ready	ready	\N
2418	1628	1	strength	strength	\N
2419	1629	1	capital (city)	capital	city
2420	1630	1	flat	flat	\N
2421	1631	1	dictator	dictator	\N
2422	1632	1	health	health	\N
2423	1633	1	record (written account)	record	written account
2424	1633	2	contract	contract	\N
2425	1634	1	record	record	\N
2426	1635	1	bottle	bottle	\N
2427	1636	1	crown	crown	\N
2428	1637	1	anchor	anchor	\N
2429	1638	1	cabin	cabin	\N
2430	1638	2	hut	hut	\N
2431	1639	1	rib	rib	\N
2432	1640	1	frustrate	frustrate	\N
2433	1641	1	capsule	capsule	\N
2434	1642	1	want	want	\N
2435	1642	2	require	require	\N
2436	1642	3	oblige	oblige	\N
2437	1642	4	desire	desire	\N
2438	1642	5	crave	crave	\N
2439	1642	6	wish	wish	\N
2440	1643	1	lie	lie	\N
2441	1644	1	lie	lie	\N
2442	1645	1	liar	liar	\N
2443	1646	1	slogan	slogan	\N
2444	1647	1	dish	dish	\N
2445	1647	2	plate	plate	\N
2446	1647	3	bowl	bowl	\N
2447	1647	4	cup	cup	\N
2448	1647	5	platter	platter	\N
2449	1648	1	cold	cold	\N
2450	1649	1	tight	tight	\N
2451	1649	2	tense	tense	\N
2452	1649	3	firm	firm	\N
2453	1649	4	narrow	narrow	\N
2454	1649	5	compact	compact	\N
2455	1650	1	spell (of magic)	spell	of magic
2456	1651	1	chest	chest	\N
2457	1652	1	chore	chore	\N
2458	1653	1	laundry	laundry	\N
2459	1654	1	fight	fight	\N
2460	1654	2	attack	attack	\N
2461	1655	1	fight	fight	\N
2462	1656	1	step (one level of stairs)	step	one level of stairs
2463	1657	1	silly	silly	\N
2464	1657	2	absurd	absurd	\N
2465	1658	1	den	den	\N
2466	1659	1	bite	bite	\N
2467	1659	2	chew	chew	\N
2468	1660	1	zoo	zoo	\N
2469	1661	1	helmet	helmet	\N
2470	1662	1	homeland	homeland	\N
2471	1662	2	motherland	motherland	\N
2472	1663	1	emotion	emotion	\N
2473	1663	2	affection	affection	\N
2474	1663	3	passion	passion	\N
2475	1664	1	agony	agony	\N
2476	1665	1	lyrics	lyrics	\N
2477	1666	1	camera	camera	\N
2478	1667	1	arsenal	arsenal	\N
2479	1668	1	kettle	kettle	\N
2480	1669	1	siege	siege	\N
2481	1670	1	substitute	substitute	\N
2482	1671	1	bell	bell	\N
2483	1672	1	parsley	parsley	\N
2484	1673	1	reception (of office or hotel)	reception	of office or hotel
2485	1674	1	fashion	fashion	\N
2486	1675	1	public	public	\N
2487	1676	1	wander	wander	\N
2488	1677	1	cord	cord	\N
2489	1678	1	come	come	\N
2490	1678	2	go	go	\N
2491	1678	3	arrive	arrive	\N
2492	1678	4	become (change into)	become	change into
2493	1678	5	get	get	\N
2494	1678	6	occur	occur	\N
2495	1679	1	leather	leather	\N
2496	1680	1	suspect	suspect	\N
2497	1680	2	estimate	estimate	\N
2498	1681	1	suspicious	suspicious	\N
2499	1682	1	clap	clap	\N
2500	1682	2	pat	pat	\N
2501	1683	1	reign	reign	\N
2502	1684	1	recover	recover	\N
2503	1685	1	haunt	haunt	\N
2504	1686	1	monster	monster	\N
2505	1686	2	beast	beast	\N
2506	1687	1	ask (inquire)	ask	inquire
2507	1687	2	ask (request)	ask	request
2508	1688	1	tire	tire	\N
2509	1689	1	hose	hose	\N
2510	1690	1	loop	loop	\N
2511	1691	1	whisper	whisper	\N
2512	1692	1	surrender	surrender	\N
2513	1692	2	give up	give up	\N
2514	1693	1	merchandise	merchandise	\N
2515	1694	1	lay	lay	\N
2516	1695	1	comic	comic	\N
2517	1696	1	load	load	\N
2518	1697	1	dive	dive	\N
2519	1698	1	obey	obey	\N
2520	1699	1	many	many	\N
2521	1700	1	play (have fun)	play	have fun
2522	1700	2	compete	compete	\N
2523	1701	1	venue	venue	\N
2524	1702	1	player	player	\N
2525	1703	1	eight	eight	\N
2526	1704	1	analogy	analogy	\N
2527	1705	1	tangle	tangle	\N
2528	1706	1	sole	sole	\N
2529	1706	2	lone	lone	\N
2530	1707	1	sky	sky	\N
2531	1707	2	space (beyond Earth)	space	beyond Earth
2532	1707	3	darling	darling	\N
2533	1708	1	cage	cage	\N
2534	1708	2	crate	crate	\N
2535	1708	3	prison	prison	\N
2536	1708	4	jail	jail	\N
2537	1709	1	cave	cave	\N
2538	1709	2	tomb	tomb	\N
2539	1710	1	goat	goat	\N
2540	1711	1	honey	honey	\N
2541	1711	2	darling	darling	\N
2542	1712	1	middle	middle	\N
2543	1713	1	alternate	alternate	\N
2544	1714	1	squat	squat	\N
2545	1714	2	crouch	crouch	\N
2546	1714	3	lurk	lurk	\N
2547	1715	1	shit	shit	\N
2548	1716	1	read	read	\N
2549	1717	1	barrel	barrel	\N
2550	1717	2	cylinder	cylinder	\N
2551	1718	1	screw	screw	\N
2552	1719	1	suffocate	suffocate	\N
2553	1720	1	witness	witness	\N
2554	1721	1	bucket	bucket	\N
2555	1721	2	tub	tub	\N
2556	1721	3	basin	basin	\N
2557	1721	4	reservoir	reservoir	\N
2558	1722	1	funny	funny	\N
2559	1723	1	sneak	sneak	\N
2560	1723	2	creep	creep	\N
2561	1723	3	lurk	lurk	\N
2562	1724	1	provoke	provoke	\N
2563	1724	2	exacerbate	exacerbate	\N
2564	1725	1	gender	gender	\N
2565	1726	1	beautiful	beautiful	\N
2566	1726	2	pretty	pretty	\N
2567	1727	1	spare	spare	\N
2568	1728	1	girl	girl	\N
2569	1729	1	rust	rust	\N
2570	1730	1	fluid	fluid	\N
2571	1731	1	ash	ash	\N
2572	1732	1	custom	custom	\N
2573	1733	1	call (request the attendance of)	call	request the attendance of
2574	1734	1	actually	actually	\N
2575	1735	1	spontaneous	spontaneous	\N
2576	1736	1	coffin	coffin	\N
2577	1737	1	scare	scare	\N
2578	1737	2	frighten	frighten	\N
2579	1738	1	simple	simple	\N
2580	1738	2	poor	poor	\N
2581	1739	1	simply	simply	\N
2582	1740	1	together	together	\N
2583	1741	1	chase	chase	\N
2584	1742	1	nursery	nursery	\N
2585	1743	1	brain	brain	\N
2586	1743	2	wit	wit	\N
2587	1744	1	capture	capture	\N
2588	1744	2	seize	seize	\N
2589	1745	1	pear	pear	\N
2590	1746	1	tunnel	tunnel	\N
2591	1747	1	cull	cull	\N
2592	1748	1	sketch	sketch	\N
2593	1749	1	bow	bow	\N
2594	1750	1	invade	invade	\N
2595	1751	1	wink	wink	\N
2596	1752	1	technology	technology	\N
2597	1753	1	technological	technological	\N
2598	1754	1	fiber	fiber	\N
2599	1755	1	grandfather	grandfather	\N
2600	1756	1	sensible	sensible	\N
2601	1757	1	rubber	rubber	\N
2602	1758	1	demand	demand	\N
2603	1758	2	impose	impose	\N
2604	1759	1	lightning	lightning	\N
2605	1760	1	therefore	therefore	\N
2606	1760	2	thus	thus	\N
2607	1761	1	block	block	\N
2608	1761	2	cube	cube	\N
2609	1762	1	arrange	arrange	\N
2610	1762	2	organize	organize	\N
2611	1763	1	organization	organization	\N
2612	1764	1	area	area	\N
2613	1764	2	region	region	\N
2614	1765	1	sense	sense	\N
2615	1766	1	keen	keen	\N
2616	1767	1	program	program	\N
2617	1768	1	panic	panic	\N
2618	1769	1	origin	origin	\N
2619	1769	2	root	root	\N
2620	1770	1	not	not	\N
2621	1771	1	courtesy	courtesy	\N
2622	1772	1	obese	obese	\N
2623	1773	1	moon	moon	\N
2624	1774	1	massage	massage	\N
2625	1775	1	elf	elf	\N
2626	1776	1	project	project	\N
2627	1777	1	car	car	\N
2628	1778	1	promise	promise	\N
2629	1778	2	assure	assure	\N
2630	1779	1	orbit	orbit	\N
2631	1780	1	head	head	\N
2632	1781	1	leader	leader	\N
2633	1782	1	skull	skull	\N
2634	1783	1	trip	trip	\N
2635	1784	1	discourage	discourage	\N
2636	1784	2	inhibit	inhibit	\N
2637	1784	3	deter	deter	\N
2638	1785	1	seduce	seduce	\N
2639	1785	2	lure	lure	\N
2640	1785	3	tempt	tempt	\N
2641	1786	1	elect	elect	\N
2642	1787	1	harm	harm	\N
2643	1787	2	impair	impair	\N
2644	1788	1	diaper	diaper	\N
2645	1789	1	accent (of language)	accent	of language
2646	1790	1	partner	partner	\N
2647	1791	1	web	web	\N
2648	1792	1	would	would	\N
2649	1793	1	charity	charity	\N
2650	1794	1	guest	guest	\N
2651	1794	2	patron	patron	\N
2652	1795	1	trick	trick	\N
2653	1795	2	deceive	deceive	\N
2654	1795	3	bluff	bluff	\N
2655	1796	1	uniform	uniform	\N
2656	1796	2	costume	costume	\N
2657	1797	1	thing	thing	\N
2658	1797	2	stuff	stuff	\N
2659	1797	3	matter (substance; material)	matter	substance; material
2660	1797	4	object	object	\N
2661	1797	5	item	item	\N
2662	1798	1	his	his	\N
2663	1799	1	live	live	\N
2664	1799	2	survive	survive	\N
2665	1799	3	withstand	withstand	\N
2666	1800	1	life (living organism)	life	living organism
2667	1801	1	wildlife	wildlife	\N
2668	1802	1	chance	chance	\N
2669	1802	2	odds	odds	\N
2670	1802	3	luck	luck	\N
2671	1803	1	roam	roam	\N
2672	1803	2	prowl	prowl	\N
2673	1804	1	delay	delay	\N
2674	1804	2	postpone	postpone	\N
2675	1804	3	stall	stall	\N
2676	1805	1	rabbit	rabbit	\N
2677	1806	1	beer	beer	\N
2678	1807	1	replace	replace	\N
2679	1808	1	value	value	\N
2680	1809	1	animate	animate	\N
2681	1810	1	greed	greed	\N
2682	1811	1	today	today	\N
2683	1811	2	now	now	\N
2684	1812	1	me	me	\N
2685	1813	1	red	red	\N
2686	1814	1	patriot	patriot	\N
2687	1815	1	trap	trap	\N
2688	1816	1	regard	regard	\N
2689	1816	2	deem	deem	\N
2690	1817	1	crystal	crystal	\N
2691	1817	2	prism	prism	\N
2692	1818	1	permanent	permanent	\N
2693	1819	1	dry	dry	\N
2694	1819	2	crisp	crisp	\N
2695	1820	1	box	box	\N
2696	1820	2	crate	crate	\N
2697	1821	1	trunk (large box)	trunk	large box
2698	1822	1	steel	steel	\N
2699	1822	2	iron	iron	\N
2700	1823	1	contaminate	contaminate	\N
2701	1824	1	donate	donate	\N
2702	1825	1	never	never	\N
2703	1826	1	strip	strip	\N
2704	1827	1	art	art	\N
2705	1828	1	weather	weather	\N
2706	1828	2	climate	climate	\N
2707	1829	1	pray	pray	\N
2708	1830	1	milk	milk	\N
2709	1831	1	artist	artist	\N
2710	1832	1	beg	beg	\N
2711	1833	1	blade	blade	\N
2712	1834	1	razor	razor	\N
2713	1835	1	favorite	favorite	\N
2714	1835	2	popular	popular	\N
2715	1835	3	famous	famous	\N
2716	1836	1	obsess	obsess	\N
2717	1837	1	check	check	\N
2718	1837	2	confirm	confirm	\N
2719	1838	1	restrict	restrict	\N
2720	1838	2	confine	confine	\N
2721	1839	1	as	as	\N
2722	1840	1	nowhere	nowhere	\N
2723	1841	1	famous	famous	\N
2724	1842	1	kidney	kidney	\N
2725	1843	1	exploit	exploit	\N
2726	1844	1	fit	fit	\N
2727	1844	2	apply	apply	\N
2728	1845	1	tower	tower	\N
2729	1846	1	olive	olive	\N
2730	1847	1	officer	officer	\N
2731	1848	1	boyfriend	boyfriend	\N
2732	1848	2	girlfriend	girlfriend	\N
2733	1849	1	for (a period of time or length of distance)	for	a period of time or length of distance
2734	1850	1	become (begin to be)	become	begin to be
2735	1850	2	become (change into)	become	change into
2736	1851	1	light (weight)	light	weight
2737	1852	1	hospital	hospital	\N
2738	1852	2	ward	ward	\N
2739	1853	1	lose	lose	\N
2740	1854	1	piano	piano	\N
2741	1855	1	interpret	interpret	\N
2742	1855	2	translate	translate	\N
2743	1856	1	through	through	\N
2744	1857	1	inhale	inhale	\N
2745	1858	1	fringe	fringe	\N
2746	1858	2	mane	mane	\N
2747	1859	1	sugar	sugar	\N
2748	1860	1	radiate	radiate	\N
2749	1861	1	coat	coat	\N
2750	1861	2	jacket	jacket	\N
2751	1861	3	layer	layer	\N
2752	1861	4	cloak	cloak	\N
2753	1862	1	out	out	\N
2754	1862	2	outside	outside	\N
2755	1863	1	disguise	disguise	\N
2756	1863	2	deceive	deceive	\N
2757	1864	1	toddler	toddler	\N
2758	1865	1	demographic	demographic	\N
2759	1866	1	lung	lung	\N
2760	1867	1	aesthetic	aesthetic	\N
2761	1868	1	chop	chop	\N
2762	1869	1	warm	warm	\N
2763	1870	1	feather	feather	\N
2764	1871	1	state (condition)	state	condition
2765	1871	2	condition (state)	condition	state
2766	1872	1	great (very large)	great	very large
2767	1872	2	enormous	enormous	\N
2768	1873	1	disturb	disturb	\N
2769	1873	2	disrupt	disrupt	\N
2770	1874	1	bump	bump	\N
2771	1875	1	flash	flash	\N
2772	1876	1	tap (faucet)	tap	faucet
2773	1877	1	pole	pole	\N
2774	1877	2	mast	mast	\N
2775	1878	1	trust	trust	\N
2776	1879	1	backward	backward	\N
2777	1880	1	attach	attach	\N
2778	1880	2	stick	stick	\N
2779	1881	1	blind	blind	\N
2780	1882	1	drain	drain	\N
2781	1883	1	frenzy	frenzy	\N
2782	1884	1	around	around	\N
2783	1885	1	half	half	\N
2784	1886	1	linen	linen	\N
2785	1887	1	busy	busy	\N
2786	1888	1	compose	compose	\N
2787	1889	1	pot	pot	\N
2788	1890	1	cauldron	cauldron	\N
2789	1891	1	anything	anything	\N
2790	1892	1	whose	whose	\N
2791	1893	1	child (young human being)	child	young human being
2792	1893	2	child (son or daughter of any age)	child	son or daughter of any age
2793	1894	1	desk	desk	\N
2794	1895	1	verse	verse	\N
2795	1896	1	finger	finger	\N
2796	1896	2	claw	claw	\N
2797	1896	3	hook	hook	\N
2798	1897	1	toe	toe	\N
2799	1898	1	clinic	clinic	\N
2800	1899	1	suck	suck	\N
2801	1899	2	extract	extract	\N
2802	1899	3	pluck	pluck	\N
2803	1900	1	ginger	ginger	\N
2804	1901	1	crest	crest	\N
2805	1902	1	turn	turn	\N
2806	1902	2	rotate	rotate	\N
2807	1902	3	wind	wind	\N
2808	1903	1	later	later	\N
2809	1904	1	descendant	descendant	\N
2810	1904	2	heir	heir	\N
2811	1905	1	work (function)	work	function
2812	1906	1	decorate	decorate	\N
2813	1907	1	afford	afford	\N
2814	1908	1	bully	bully	\N
2815	1909	1	friend	friend	\N
2816	1909	2	acquaintance	acquaintance	\N
2817	1910	1	calf	calf	\N
2818	1911	1	benign	benign	\N
2819	1911	2	gentle	gentle	\N
2820	1912	1	indicate	indicate	\N
2821	1912	2	express	express	\N
2822	1913	1	shape	shape	\N
2823	1913	2	architecture	architecture	\N
2824	1914	1	third	third	\N
2825	1915	1	accurate	accurate	\N
2826	1915	2	valid	valid	\N
2827	1916	1	fly	fly	\N
2828	1917	1	flu	flu	\N
2829	1918	1	escort	escort	\N
2830	1919	1	birth	birth	\N
2831	1920	1	range	range	\N
2832	1920	2	extent	extent	\N
2833	1921	1	still	still	\N
2834	1922	1	medal	medal	\N
2835	1922	2	badge	badge	\N
2836	1922	3	symbol	symbol	\N
2837	1923	1	war	war	\N
2838	1924	1	crusade	crusade	\N
2839	1925	1	worry	worry	\N
2840	1926	1	warrior	warrior	\N
2841	1927	1	delicious	delicious	\N
2842	1928	1	arrest	arrest	\N
2843	1929	1	bald	bald	\N
2844	1930	1	usual	usual	\N
2845	1931	1	usually	usually	\N
2846	1932	1	bread	bread	\N
2847	1933	1	cake	cake	\N
2848	1934	1	vicious	vicious	\N
2849	1934	2	cruel	cruel	\N
2850	1934	3	wild	wild	\N
2851	1935	1	bed	bed	\N
2852	1935	2	mattress	mattress	\N
2853	1936	1	belong	belong	\N
2854	1937	1	policy	policy	\N
2855	1938	1	match (for fire)	match	for fire
2856	1939	1	supplement	supplement	\N
2857	1940	1	tide	tide	\N
2858	1941	1	eclipse	eclipse	\N
2859	1942	1	percent	percent	\N
2860	1943	1	broom	broom	\N
2861	1944	1	spine	spine	\N
2862	1945	1	mound	mound	\N
2863	1946	1	university	university	\N
2864	1946	2	academy	academy	\N
2865	1947	1	wear	wear	\N
2866	1947	2	put on	put on	\N
2867	1948	1	guess	guess	\N
2868	1948	2	estimate	estimate	\N
2869	1949	1	guess	guess	\N
2870	1950	1	dream	dream	\N
2871	1951	1	dream	dream	\N
2872	1952	1	cat	cat	\N
2873	1953	1	tablet	tablet	\N
2874	1953	2	slab	slab	\N
2875	1953	3	loaf	loaf	\N
2876	1954	1	sick	sick	\N
2877	1954	2	ill	ill	\N
2878	1954	3	unwell	unwell	\N
2879	1955	1	fence	fence	\N
2880	1955	2	barrier	barrier	\N
2881	1956	1	town	town	\N
2882	1956	2	city	city	\N
2883	1957	1	village	village	\N
2884	1958	1	resort	resort	\N
2885	1959	1	defeat	defeat	\N
2886	1959	2	beat	beat	\N
2887	1960	1	pair	pair	\N
2888	1961	1	island	island	\N
2889	1962	1	peninsula	peninsula	\N
2890	1963	1	port	port	\N
2891	1964	1	fabric	fabric	\N
2892	1964	2	textile	textile	\N
2893	1965	1	wind	wind	\N
2894	1966	1	reef	reef	\N
2895	1967	1	tattoo	tattoo	\N
2896	1968	1	different	different	\N
2897	1968	2	various	various	\N
2898	1968	3	unique	unique	\N
2899	1969	1	joke	joke	\N
2900	1970	1	cousin	cousin	\N
2901	1971	1	giant	giant	\N
2902	1972	1	garden	garden	\N
2903	1973	1	gardener	gardener	\N
2904	1974	1	sequence	sequence	\N
2905	1974	2	order	order	\N
2906	1975	1	order	order	\N
2907	1976	1	demon	demon	\N
2908	1977	1	choke	choke	\N
2909	1978	1	touch	touch	\N
2910	1978	2	feel (sense by touch)	feel	sense by touch
2911	1979	1	found	found	\N
2912	1979	2	establish	establish	\N
2913	1980	1	help	help	\N
2914	1980	2	assist	assist	\N
2915	1980	3	amend	amend	\N
2916	1980	4	improve	improve	\N
2917	1980	5	relieve	relieve	\N
2918	1981	1	help	help	\N
2919	1982	1	trail	trail	\N
2920	1983	1	lust	lust	\N
2921	1984	1	rebel	rebel	\N
2922	1984	2	guerrilla	guerrilla	\N
2923	1985	1	angry	angry	\N
2924	1985	2	mad	mad	\N
2925	1986	1	magic	magic	\N
2926	1987	1	goal (objective)	goal	objective
2927	1987	2	target	target	\N
2928	1988	1	attract	attract	\N
2929	1988	2	lure	lure	\N
2930	1989	1	attractive	attractive	\N
2931	1990	1	click	click	\N
2932	1991	1	erection	erection	\N
2933	1992	1	dungeon	dungeon	\N
2934	1993	1	dig	dig	\N
2935	1993	2	scoop	scoop	\N
2936	1994	1	fungus	fungus	\N
2937	1995	1	urine	urine	\N
2938	1996	1	life (lifetime)	life	lifetime
2939	1996	2	life (soul)	life	soul
2940	1997	1	culture	culture	\N
2941	1997	2	tradition	tradition	\N
2942	1997	3	ritual	ritual	\N
2943	1998	1	premiere	premiere	\N
2944	1999	1	cultural	cultural	\N
2945	2000	1	picture	picture	\N
2946	2001	1	reproduce	reproduce	\N
2947	2002	1	cram	cram	\N
2948	2002	2	jam	jam	\N
2949	2002	3	squeeze	squeeze	\N
2950	2003	1	system	system	\N
2951	2004	1	tribe	tribe	\N
2952	2005	1	return	return	\N
2953	2005	2	go back	go back	\N
2954	2006	1	story	story	\N
2955	2006	2	fable	fable	\N
2956	2006	3	plot	plot	\N
2957	2006	4	fiction	fiction	\N
2958	2006	5	narrative	narrative	\N
2959	2006	6	novel	novel	\N
2960	2007	1	history	history	\N
2961	2008	1	rugged	rugged	\N
2962	2009	1	surround	surround	\N
2963	2010	1	drench	drench	\N
2964	2010	2	flush	flush	\N
2965	2011	1	stomach	stomach	\N
2966	2011	2	gut	gut	\N
2967	2012	1	paralyze	paralyze	\N
2968	2013	1	regret	regret	\N
2969	2014	1	stretch	stretch	\N
2970	2015	1	both	both	\N
2971	2016	1	amount	amount	\N
2972	2016	2	quantity	quantity	\N
2973	2017	1	mass	mass	\N
2974	2018	1	exhibit	exhibit	\N
2975	2019	1	purpose	purpose	\N
2976	2020	1	carrot	carrot	\N
2977	2021	1	stick	stick	\N
2978	2021	2	cling	cling	\N
2979	2022	1	sticky	sticky	\N
2980	2023	1	enjoy	enjoy	\N
2981	2023	2	appreciate	appreciate	\N
2982	2024	1	ugly	ugly	\N
2983	2024	2	awful	awful	\N
2984	2024	3	terrible	terrible	\N
2985	2025	1	gay	gay	\N
2986	2025	2	homosexual	homosexual	\N
2987	2026	1	city	city	\N
2988	2027	1	instant	instant	\N
2989	2028	1	black	black	\N
2990	2028	2	blue	blue	\N
2991	2028	3	purple	purple	\N
2992	2028	4	green	green	\N
2993	2029	1	juice	juice	\N
2994	2030	1	mug	mug	\N
2995	2031	1	awesome	awesome	\N
2996	2032	1	brass	brass	\N
2997	2033	1	own	own	\N
2998	2033	2	possess	possess	\N
2999	2034	1	owner	owner	\N
3000	2035	1	world	world	\N
3001	2035	2	sphere	sphere	\N
3002	2036	1	steep	steep	\N
3003	2037	1	wrap	wrap	\N
3004	2037	2	drape	drape	\N
3005	2038	1	cry	cry	\N
3006	2038	2	sob	sob	\N
3007	2038	3	weep	weep	\N
3008	2038	4	mourn	mourn	\N
3009	2038	5	lament	lament	\N
3010	2039	1	defend	defend	\N
3011	2039	2	protect	protect	\N
3012	2039	3	resist	resist	\N
3013	2039	4	withstand	withstand	\N
3014	2039	5	justify	justify	\N
3015	2040	1	membrane	membrane	\N
3016	2041	1	tape	tape	\N
3017	2042	1	deploy	deploy	\N
3018	2043	1	miss (not hit)	miss	not hit
3019	2043	2	miss (not take advantage of)	miss	not take advantage of
3020	2044	1	stiff	stiff	\N
3021	2045	1	clause	clause	\N
3022	2046	1	take apart	take apart	\N
3023	2046	2	dismantle	dismantle	\N
3024	2047	1	bathroom	bathroom	\N
3025	2048	1	manipulate	manipulate	\N
3026	2049	1	disease	disease	\N
3027	2049	2	defect	defect	\N
3028	2050	1	oil	oil	\N
3029	2050	2	grease	grease	\N
3030	2051	1	code	code	\N
3031	2052	1	long (want for)	long	want for
3032	2053	1	shout	shout	\N
3033	2053	2	yell	yell	\N
3034	2053	3	call (cry out)	call	cry out
3035	2054	1	crust	crust	\N
3036	2054	2	bark (of tree)	bark	of tree
3037	2055	1	fan (enthusiast)	fan	enthusiast
3038	2056	1	butt	butt	\N
3039	2057	1	soft	soft	\N
3040	2057	2	smooth	smooth	\N
3041	2057	3	gentle	gentle	\N
3042	2058	1	damn	damn	\N
3043	2059	1	snack	snack	\N
3044	2060	1	put (place)	put	place
3045	2060	2	put on	put on	\N
3046	2061	1	we	we	\N
3047	2062	1	herd	herd	\N
3048	2062	2	flock	flock	\N
3049	2063	1	source	source	\N
3050	2063	2	origin	origin	\N
3051	2063	3	well	well	\N
3052	2063	4	resource	resource	\N
3053	2064	1	erupt	erupt	\N
3054	2065	1	quit	quit	\N
3055	2065	2	give up	give up	\N
3056	2066	1	carry out	carry out	\N
3057	2066	2	implement	implement	\N
3058	2067	1	organism	organism	\N
3059	2068	1	vinegar	vinegar	\N
3060	2069	1	kid	kid	\N
3061	2070	1	parallel	parallel	\N
3062	2071	1	villain	villain	\N
3063	2072	1	tie	tie	\N
3064	2073	1	six	six	\N
3065	2074	1	first	first	\N
3066	2075	1	announce	announce	\N
3067	2075	2	proclaim	proclaim	\N
3068	2076	1	celebrity	celebrity	\N
3069	2077	1	sponsor	sponsor	\N
3070	2078	1	diary	diary	\N
3071	2079	1	police	police	\N
3072	2080	1	option	option	\N
3073	2081	1	electricity	electricity	\N
3074	2082	1	blow	blow	\N
3075	2083	1	museum	museum	\N
3076	2084	1	sample	sample	\N
3077	2085	1	awkward	awkward	\N
3078	2086	1	unit	unit	\N
3079	2087	1	embassy	embassy	\N
3080	2088	1	time	time	\N
3081	2088	2	past	past	\N
3082	2089	1	future	future	\N
3083	2090	1	thank	thank	\N
3084	2090	2	praise	praise	\N
3085	2090	3	bless	bless	\N
3086	2090	4	admire	admire	\N
3087	2091	1	install	install	\N
3088	2092	1	catalog	catalog	\N
3089	2093	1	creek	creek	\N
3090	2094	1	since	since	\N
3091	2095	1	crash	crash	\N
3092	2095	2	collide	collide	\N
3093	2096	1	nutrition	nutrition	\N
3094	2097	1	drama	drama	\N
3095	2097	2	story	story	\N
3096	2097	3	fable	fable	\N
3097	2098	1	sometimes	sometimes	\N
3098	2099	1	seat	seat	\N
3099	2099	2	chair	chair	\N
3100	2099	3	buttocks	buttocks	\N
3101	2099	4	stool (seat)	stool	seat
3102	2100	1	share	share	\N
3103	2101	1	week	week	\N
3104	2102	1	say	say	\N
3105	2103	1	judge	judge	\N
3106	2104	1	borrow	borrow	\N
3107	2105	1	dare	dare	\N
3108	2106	1	social	social	\N
3109	2107	1	their	their	\N
3110	2108	1	perch	perch	\N
3111	2109	1	practical	practical	\N
3112	2109	2	pragmatic	pragmatic	\N
3113	2110	1	sock	sock	\N
3114	2111	1	shock	shock	\N
3115	2111	2	startle	startle	\N
3116	2112	1	swift	swift	\N
3117	2113	1	campaign	campaign	\N
3118	2114	1	love	love	\N
3119	2114	2	admire	admire	\N
3120	2115	1	romance	romance	\N
3121	2116	1	lover	lover	\N
3122	2117	1	dog	dog	\N
3123	2118	1	fox	fox	\N
3124	2119	1	sponge	sponge	\N
3125	2120	1	groan	groan	\N
3126	2120	2	moan	moan	\N
3127	2121	1	cheap	cheap	\N
3128	2122	1	hag (old woman)	hag	old woman
3129	2123	1	daughter	daughter	\N
3130	2124	1	present	present	\N
3131	2124	2	gift	gift	\N
3132	2124	3	souvenir	souvenir	\N
3133	2125	1	amuse	amuse	\N
3134	2126	1	drip	drip	\N
3135	2127	1	legend	legend	\N
3136	2127	2	myth	myth	\N
3137	2128	1	post	post	\N
3138	2129	1	ring	ring	\N
3139	2130	1	billion	billion	\N
3140	2131	1	apple	apple	\N
3141	2132	1	kitten	kitten	\N
3142	2133	1	assign	assign	\N
3143	2134	1	puppy	puppy	\N
3144	2135	1	tribunal	tribunal	\N
3145	2136	1	confirm	confirm	\N
3146	2136	2	validate	validate	\N
3147	2136	3	verify	verify	\N
3148	2137	1	torch	torch	\N
3149	2137	2	lamp	lamp	\N
3150	2138	1	shelf	shelf	\N
3151	2138	2	rack	rack	\N
3152	2139	1	tropical	tropical	\N
3153	2140	1	property	property	\N
3154	2141	1	medium	medium	\N
3155	2142	1	hotel	hotel	\N
3156	2142	2	inn	inn	\N
3157	2142	3	lodge	lodge	\N
3158	2143	1	rock (move back and forth)	rock	move back and forth
3159	2143	2	toss	toss	\N
3160	2144	1	attitude	attitude	\N
3161	2145	1	heaven	heaven	\N
3162	2145	2	paradise	paradise	\N
3163	2146	1	space (empty area)	space	empty area
3164	2146	2	room (space)	room	space
3165	2147	1	earthquake	earthquake	\N
3166	2148	1	altitude	altitude	\N
3167	2149	1	even	even	\N
3168	2149	2	equal	equal	\N
3169	2149	3	smooth	smooth	\N
3170	2149	4	equivalent	equivalent	\N
3171	2149	5	sleek	sleek	\N
3172	2150	1	casual	casual	\N
3173	2151	1	inflict	inflict	\N
3174	2151	2	impose	impose	\N
3175	2152	1	ministry	ministry	\N
3176	2152	2	embassy	embassy	\N
3177	2153	1	fur	fur	\N
3178	2154	1	join	join	\N
3179	2154	2	marry	marry	\N
3180	2154	3	connect	connect	\N
3181	2154	4	combine	combine	\N
3182	2154	5	bond	bond	\N
3183	2155	1	joint	joint	\N
3184	2156	1	church	church	\N
3185	2156	2	chapel	chapel	\N
3186	2156	3	religion	religion	\N
3187	2157	1	may	may	\N
3188	2158	1	religious	religious	\N
3189	2159	1	reason	reason	\N
3190	2159	2	logic	logic	\N
3191	2159	3	rationale	rationale	\N
3192	2160	1	logical	logical	\N
3193	2161	1	sad	sad	\N
3194	2162	1	lens	lens	\N
3195	2163	1	immune	immune	\N
3196	2163	2	exempt	exempt	\N
3197	2164	1	sun	sun	\N
3198	2164	2	light	light	\N
3199	2165	1	beside	beside	\N
3200	2166	1	curtain	curtain	\N
3201	2167	1	jar	jar	\N
3202	2168	1	gross	gross	\N
3203	2169	1	bureaucracy	bureaucracy	\N
3204	2170	1	either	either	\N
3205	2171	1	list	list	\N
3206	2172	1	menu	menu	\N
3207	2173	1	orchestra	orchestra	\N
3208	2173	2	choir	choir	\N
3209	2174	1	invest	invest	\N
3210	2175	1	card	card	\N
3211	2175	2	ticket	ticket	\N
3212	2175	3	voucher	voucher	\N
3213	2175	4	sheet	sheet	\N
3214	2176	1	evil	evil	\N
3215	2176	2	mean	mean	\N
3216	2176	3	rude	rude	\N
3217	2177	1	do	do	\N
3218	2178	1	your	your	\N
3219	2179	1	loser	loser	\N
3220	2180	1	contrast	contrast	\N
3221	2181	1	weave	weave	\N
3222	2182	1	consult	consult	\N
3223	2183	1	serve	serve	\N
3224	2183	2	treat	treat	\N
3225	2184	1	sleep	sleep	\N
3226	2184	2	nap	nap	\N
3227	2185	1	sleep	sleep	\N
3228	2186	1	caterpillar	caterpillar	\N
3229	2187	1	nasty	nasty	\N
3230	2188	1	down	down	\N
3231	2189	1	be (age)	be	age
3232	2190	1	egg	egg	\N
3233	2191	1	trousers	trousers	\N
3234	2191	2	pants	pants	\N
3235	2192	1	disaster	disaster	\N
3236	2192	2	catastrophe	catastrophe	\N
3237	2193	1	kind	kind	\N
3238	2193	2	type	type	\N
3239	2193	3	breed	breed	\N
3240	2194	1	prototype	prototype	\N
3241	2195	1	matter (substance; material)	matter	substance; material
3242	2195	2	content	content	\N
3243	2196	1	obscure	obscure	\N
3244	2197	1	enforce	enforce	\N
3245	2198	1	learn	learn	\N
3246	2199	1	let	let	\N
3247	2199	2	allow (let)	allow	let
3248	2199	3	approve	approve	\N
3249	2199	4	tolerate	tolerate	\N
3250	2199	5	enable	enable	\N
3251	2199	6	permit	permit	\N
3252	2200	1	chin	chin	\N
3253	2200	2	jaw	jaw	\N
3254	2201	1	compare	compare	\N
3255	2202	1	insure	insure	\N
3256	2202	2	assure	assure	\N
3257	2202	3	guarantee	guarantee	\N
3258	2203	1	naked	naked	\N
3259	2203	2	nude	nude	\N
3260	2204	1	focus	focus	\N
3261	2205	1	civilian	civilian	\N
3262	2205	2	citizen	citizen	\N
3263	2206	1	paradox	paradox	\N
3264	2207	1	soap	soap	\N
3265	2208	1	body	body	\N
3266	2209	1	trailer	trailer	\N
3267	2210	1	scrub	scrub	\N
3268	2210	2	rub	rub	\N
3269	2211	1	pulse	pulse	\N
3270	2211	2	rhythm	rhythm	\N
3271	2212	1	tackle	tackle	\N
3272	2213	1	tired (needing sleep)	tired	needing sleep
3273	2213	2	tired (needing rest)	tired	needing rest
3274	2214	1	throne	throne	\N
3275	2215	1	cure	cure	\N
3276	2216	1	match (game)	match	game
3277	2216	2	contest	contest	\N
3278	2217	1	spin	spin	\N
3279	2218	1	deny	deny	\N
3280	2218	2	contradict	contradict	\N
3281	2218	3	veto	veto	\N
3282	2219	1	fair	fair	\N
3283	2219	2	just	just	\N
3284	2219	3	moral	moral	\N
3285	2220	1	shovel	shovel	\N
3286	2221	1	dynamics	dynamics	\N
3287	2222	1	vanilla	vanilla	\N
3288	2223	1	holy	holy	\N
3289	2223	2	sacred	sacred	\N
3290	2224	1	tear	tear	\N
3291	2225	1	schedule	schedule	\N
3292	2225	2	roster	roster	\N
3293	2226	1	nervous	nervous	\N
3294	2227	1	cross	cross	\N
3295	2228	1	scrap	scrap	\N
3296	2229	1	stem	stem	\N
3297	2230	1	spinach	spinach	\N
3298	2231	1	canvas	canvas	\N
3299	2232	1	shelter	shelter	\N
3300	2232	2	bunker	bunker	\N
3301	2233	1	screw	screw	\N
3302	2234	1	stay	stay	\N
3303	2234	2	remain	remain	\N
3304	2234	3	persist	persist	\N
3305	2235	1	improve	improve	\N
3306	2235	2	enhance	enhance	\N
3307	2235	3	amend	amend	\N
3308	2236	1	castle	castle	\N
3309	2237	1	pedestrian	pedestrian	\N
3310	2238	1	loose	loose	\N
3311	2239	1	shrimp	shrimp	\N
3312	2240	1	symptom	symptom	\N
3313	2241	1	logo	logo	\N
3314	2242	1	pregnant	pregnant	\N
3315	2243	1	by (using the means of)	by	using the means of
3316	2243	2	by (using a route)	by	using a route
3317	2244	1	shift	shift	\N
3318	2245	1	cupboard	cupboard	\N
3319	2246	1	research	research	\N
3320	2247	1	research	research	\N
3321	2248	1	sweet	sweet	\N
3322	2248	2	delicious	delicious	\N
3323	2249	1	command	command	\N
3324	2249	2	dominate	dominate	\N
3325	2250	1	go down	go down	\N
3326	2250	2	descend	descend	\N
3327	2251	1	constitution	constitution	\N
3328	2252	1	clear	clear	\N
3329	2253	1	row	row	\N
3330	2254	1	thousand	thousand	\N
3331	2255	1	haggle	haggle	\N
3332	2255	2	negotiate	negotiate	\N
3333	2256	1	achieve	achieve	\N
3334	2256	2	accomplish	accomplish	\N
3335	2256	3	work (have desired result)	work	have desired result
3336	2257	1	vest	vest	\N
3337	2258	1	tactic	tactic	\N
3338	2259	1	compound	compound	\N
3339	2260	1	task	task	\N
3340	2261	1	border	border	\N
3341	2261	2	boundary	boundary	\N
3342	2261	3	margin	margin	\N
3343	2261	4	verge	verge	\N
3344	2262	1	close	close	\N
3345	2262	2	shut	shut	\N
3346	2262	3	block	block	\N
3347	2262	4	deter	deter	\N
3348	2263	1	past	past	\N
3349	2264	1	pretty	pretty	\N
3350	2265	1	fun	fun	\N
3351	2266	1	full	full	\N
3352	2267	1	tremble	tremble	\N
3353	2267	2	vibrate	vibrate	\N
3354	2268	1	pasta	pasta	\N
3355	2269	1	lean	lean	\N
3356	2269	2	tilt	tilt	\N
3357	2270	1	confront	confront	\N
3358	2270	2	resist	resist	\N
3359	2271	1	abdomen	abdomen	\N
3360	2271	2	midriff	midriff	\N
3361	2272	1	limp	limp	\N
3362	2273	1	guard	guard	\N
3363	2274	1	pepper	pepper	\N
3364	2275	1	astonish	astonish	\N
3365	2275	2	shock	shock	\N
3366	2276	1	bud	bud	\N
3367	2276	2	fetus	fetus	\N
3368	2276	3	embryo	embryo	\N
3369	2276	4	spark	spark	\N
3370	2277	1	idea	idea	\N
3371	2277	2	opinion	opinion	\N
3372	2277	3	concept	concept	\N
3373	2278	1	possess	possess	\N
3374	2279	1	motif	motif	\N
3375	2280	1	already	already	\N
3376	2281	1	mark	mark	\N
3377	2281	2	stain	stain	\N
3378	2282	1	sweat	sweat	\N
3379	2282	2	work (toil)	work	toil
3380	2283	1	update	update	\N
3381	2284	1	explode	explode	\N
3382	2284	2	blow up	blow up	\N
3383	2285	1	inherit	inherit	\N
3384	2286	1	wardrobe	wardrobe	\N
3385	2287	1	draft	draft	\N
3386	2288	1	wizard	wizard	\N
3387	2289	1	reach	reach	\N
3388	2290	1	lobby	lobby	\N
3389	2291	1	against	against	\N
3390	2292	1	prey	prey	\N
3391	2293	1	hedge	hedge	\N
3392	2293	2	shrub	shrub	\N
3393	2294	1	country (nation)	country	nation
3394	2294	2	nation	nation	\N
3395	2295	1	that	that	\N
3396	2296	1	that	that	\N
3397	2297	1	national	national	\N
3398	2298	1	bay	bay	\N
3399	2299	1	available	available	\N
3400	2300	1	march	march	\N
3401	2301	1	miracle	miracle	\N
3402	2302	1	composite	composite	\N
3403	2302	2	hybrid	hybrid	\N
3404	2303	1	fuck (slang)	fuck	slang
3405	2304	1	slow	slow	\N
3406	2304	2	late	late	\N
3407	2305	1	recently	recently	\N
3408	2306	1	inquire	inquire	\N
3409	2307	1	employ	employ	\N
3410	2308	1	employer	employer	\N
3411	2309	1	intend	intend	\N
3412	2309	2	mean (intend)	mean	intend
3413	2310	1	scramble	scramble	\N
3414	2311	1	race (ethnicity)	race	ethnicity
3415	2311	2	ethnicity	ethnicity	\N
3416	2312	1	rank (military)	rank	military
3417	2312	2	rank (position)	rank	position
3418	2313	1	new	new	\N
3419	2313	2	recent	recent	\N
3420	2313	3	current	current	\N
3421	2314	1	color	color	\N
3422	2314	2	hue	hue	\N
3423	2314	3	paint	paint	\N
3424	2315	1	interview	interview	\N
3425	2316	1	experience	experience	\N
3426	2317	1	experience	experience	\N
3427	2318	1	cotton	cotton	\N
3428	2319	1	catch	catch	\N
3429	2319	2	capture	capture	\N
3430	2319	3	seize	seize	\N
3431	2319	4	intercept	intercept	\N
3432	2320	1	etcetera	etcetera	\N
3433	2321	1	park	park	\N
3434	2322	1	selfish	selfish	\N
3435	2323	1	bust	bust	\N
3436	2324	1	mock	mock	\N
3437	2324	2	imitate	imitate	\N
3438	2325	1	respect	respect	\N
3439	2325	2	admire	admire	\N
3440	2325	3	worship	worship	\N
3441	2326	1	respect	respect	\N
3442	2327	1	noon	noon	\N
3443	2327	2	midday	midday	\N
3444	2328	1	morning	morning	\N
3445	2329	1	growl	growl	\N
3446	2329	2	grunt	grunt	\N
3447	2330	1	pest	pest	\N
3448	2331	1	alert	alert	\N
3449	2332	1	fat (component in food)	fat	component in food
3450	2333	1	you all	you all	\N
3451	2334	1	clock	clock	\N
3452	2335	1	manage	manage	\N
3453	2336	1	manager	manager	\N
3454	2337	1	flee	flee	\N
3455	2337	2	retreat	retreat	\N
3456	2338	1	every	every	\N
3457	2338	2	each	each	\N
3458	2339	1	spider	spider	\N
3459	2340	1	puzzle	puzzle	\N
3460	2340	2	mystery	mystery	\N
3461	2340	3	maze	maze	\N
3462	2341	1	metropolis	metropolis	\N
3463	2342	1	yesterday	yesterday	\N
3464	2343	1	ant	ant	\N
3465	2344	1	authority	authority	\N
3466	2345	1	authorize	authorize	\N
3467	2346	1	search	search	\N
3468	2346	2	look up	look up	\N
3469	2346	3	explore	explore	\N
3470	2346	4	scan	scan	\N
3471	2346	5	hunt	hunt	\N
3472	2346	6	seek	seek	\N
3473	2347	1	triangle	triangle	\N
3474	2348	1	lime	lime	\N
3475	2349	1	faith	faith	\N
3476	2350	1	pat	pat	\N
3477	2351	1	flood	flood	\N
3478	2352	1	rumor	rumor	\N
3479	2352	2	gossip	gossip	\N
3480	2353	1	hunter	hunter	\N
3481	2354	1	situation (circumstances; context)	situation	circumstances; context
3482	2355	1	tolerate	tolerate	\N
3483	2356	1	rest	rest	\N
3484	2356	2	relax	relax	\N
3485	2356	3	nap	nap	\N
3486	2357	1	able	able	\N
3487	2357	2	capable	capable	\N
3488	2357	3	competent	competent	\N
3489	2358	1	site	site	\N
3490	2359	1	lot	lot	\N
3491	2360	1	advance	advance	\N
3492	2361	1	civilized	civilized	\N
3493	2362	1	appetite	appetite	\N
3494	2363	1	nature	nature	\N
3495	2363	2	environment (natural world)	environment	natural world
3496	2364	1	hang out	hang out	\N
3497	2365	1	natural	natural	\N
3498	2366	1	tonight	tonight	\N
3499	2367	1	continent	continent	\N
3500	2368	1	militia	militia	\N
3501	2369	1	innocent	innocent	\N
3502	2370	1	locker	locker	\N
3503	2371	1	reconcile	reconcile	\N
3504	2372	1	coral	coral	\N
3505	2373	1	present (time)	present	time
3506	2374	1	territory	territory	\N
3507	2375	1	book	book	\N
3508	2375	2	novel	novel	\N
3509	2375	3	fiction	fiction	\N
3510	2376	1	notebook	notebook	\N
3511	2377	1	library	library	\N
3512	2378	1	tooth	tooth	\N
3513	2378	2	tusk	tusk	\N
3514	2379	1	arch	arch	\N
3515	2379	2	arc	arc	\N
3516	2380	1	rainbow	rainbow	\N
3517	2381	1	molecule	molecule	\N
3518	2382	1	navy	navy	\N
3519	2383	1	government	government	\N
3520	2384	1	govern	govern	\N
3521	2385	1	month	month	\N
3522	2386	1	maximum	maximum	\N
3523	2387	1	scissors	scissors	\N
3524	2388	1	community	community	\N
3525	2389	1	smirk	smirk	\N
3526	2390	1	hatch	hatch	\N
3527	2391	1	scale (instrument for weighing)	scale	instrument for weighing
3528	2392	1	try (strive)	try	strive
3529	2392	2	struggle	struggle	\N
3530	2393	1	blunt	blunt	\N
3531	2394	1	wealth	wealth	\N
3532	2395	1	tone	tone	\N
3533	2395	2	pitch	pitch	\N
3534	2396	1	trigger	trigger	\N
3535	2397	1	carriage	carriage	\N
3536	2397	2	cart	cart	\N
3537	2398	1	tail	tail	\N
3538	2399	1	distinguish	distinguish	\N
3539	2400	1	gold	gold	\N
3540	2401	1	hill	hill	\N
3541	2401	2	slope	slope	\N
3542	2401	3	slant	slant	\N
3543	2401	4	dune	dune	\N
3544	2402	1	grass	grass	\N
3545	2402	2	lawn	lawn	\N
3546	2402	3	pasture	pasture	\N
3547	2403	1	bracelet	bracelet	\N
3548	2404	1	barely	barely	\N
3549	2404	2	merely	merely	\N
3550	2404	3	hardly	hardly	\N
3551	2405	1	clerk	clerk	\N
3552	2406	1	characteristic	characteristic	\N
3553	2407	1	patrol	patrol	\N
3554	2408	1	illness	illness	\N
3555	2409	1	evidence	evidence	\N
3556	2410	1	audience	audience	\N
3557	2411	1	curl	curl	\N
3558	2412	1	earring	earring	\N
3559	2413	1	referendum	referendum	\N
3560	2414	1	tray	tray	\N
3561	2414	2	platter	platter	\N
3562	2415	1	wine	wine	\N
3563	2416	1	forgive	forgive	\N
3564	2416	2	excuse	excuse	\N
3565	2416	3	vindicate	vindicate	\N
3566	2416	4	pardon	pardon	\N
3567	2417	1	excuse	excuse	\N
3568	2418	1	winery	winery	\N
3569	2419	1	deliberate	deliberate	\N
3570	2420	1	belt	belt	\N
3571	2420	2	strap	strap	\N
3572	2421	1	okay	okay	\N
3573	2422	1	defy	defy	\N
3574	2423	1	ignorant	ignorant	\N
3575	2424	1	perception	perception	\N
3576	2425	1	contract	contract	\N
3577	2426	1	candy	candy	\N
3578	2427	1	wholesome	wholesome	\N
3579	2428	1	top	top	\N
3580	2428	2	mountain	mountain	\N
3581	2428	3	peak	peak	\N
3582	2429	1	roof	roof	\N
3583	2430	1	staple	staple	\N
3584	2431	1	towel	towel	\N
3585	2432	1	whole	whole	\N
3586	2432	2	entire	entire	\N
3587	2433	1	integrity	integrity	\N
3588	2434	1	flow	flow	\N
3589	2434	2	leak	leak	\N
3590	2435	1	lizard	lizard	\N
3591	2436	1	face	face	\N
3592	2437	1	cathedral	cathedral	\N
3593	2437	2	temple	temple	\N
3594	2438	1	keep (store)	keep	store
3595	2438	2	store	store	\N
3596	2439	1	brother	brother	\N
3597	2440	1	shore	shore	\N
3598	2440	2	coast	coast	\N
3599	2441	1	beach	beach	\N
3600	2442	1	import	import	\N
3601	2443	1	show	show	\N
3602	2443	2	demonstrate	demonstrate	\N
3603	2444	1	hand	hand	\N
3604	2444	2	palm (of hand)	palm	of hand
3605	2445	1	valve	valve	\N
3606	2446	1	humble	humble	\N
3607	2446	2	modest	modest	\N
3608	2446	3	shy	shy	\N
3609	2447	1	convert	convert	\N
3610	2448	1	eel	eel	\N
3611	2449	1	call (cry out)	call	cry out
3612	2450	1	lion	lion	\N
3613	2451	1	spy	spy	\N
3614	2452	1	print	print	\N
3615	2453	1	fingerprint	fingerprint	\N
3616	2454	1	rule (law; regulation)	rule	law; regulation
3617	2454	2	condition (requirement; stipulation)	condition	requirement; stipulation
3618	2455	1	smuggle	smuggle	\N
3619	2456	1	counsel	counsel	\N
3620	2457	1	button (fastener for clothing)	button	fastener for clothing
3621	2458	1	wrong	wrong	\N
3622	2459	1	sin	sin	\N
3623	2460	1	discuss	discuss	\N
3624	2461	1	crumple	crumple	\N
3625	2461	2	ruffle	ruffle	\N
3626	2462	1	gradual	gradual	\N
3627	2463	1	consolidate	consolidate	\N
3628	2464	1	powerful	powerful	\N
3629	2465	1	underwear	underwear	\N
3630	2466	1	cook (prepare food)	cook	prepare food
3631	2467	1	before	before	\N
3632	2468	1	cabbage	cabbage	\N
3633	2469	1	ornament	ornament	\N
3634	2470	1	west	west	\N
3635	2471	1	kill	kill	\N
3636	2471	2	murder	murder	\N
3637	2471	3	execute	execute	\N
3638	2471	4	destroy	destroy	\N
3639	2472	1	killer	killer	\N
3640	2473	1	commute	commute	\N
3641	2474	1	funeral	funeral	\N
3642	2475	1	measure	measure	\N
3643	2475	2	calculate	calculate	\N
3644	2476	1	cover up	cover up	\N
3645	2477	1	owl	owl	\N
3646	2478	1	paint	paint	\N
3647	2479	1	painter	painter	\N
3648	2480	1	herb	herb	\N
3649	2480	2	flower	flower	\N
3650	2481	1	toy	toy	\N
3651	2482	1	be (permanent state)	be	permanent state
3652	2482	2	be (temporary state)	be	temporary state
3653	2483	1	scene	scene	\N
3654	2484	1	mosquito	mosquito	\N
3655	2485	1	stand	stand	\N
3656	2486	1	neighbor	neighbor	\N
3657	2487	1	song	song	\N
3658	2488	1	singer	singer	\N
3659	2489	1	sing	sing	\N
3660	2490	1	lend	lend	\N
3661	2490	2	loan	loan	\N
3662	2490	3	invest	invest	\N
3663	2491	1	chorus	chorus	\N
3664	2492	1	enough	enough	\N
3665	2493	1	liberty	liberty	\N
3666	2494	1	absorb	absorb	\N
3667	2495	1	tree	tree	\N
3668	2495	2	wood	wood	\N
3669	2496	1	aroused (sexually)	aroused	sexually
3670	2497	1	heal	heal	\N
3671	2498	1	lesson	lesson	\N
3672	2498	2	lecture	lecture	\N
3673	2499	1	meeting	meeting	\N
3674	2500	1	meet	meet	\N
3675	2501	1	exclude	exclude	\N
3676	2502	1	friction	friction	\N
3677	2503	1	qualify	qualify	\N
3678	2504	1	security	security	\N
3679	2505	1	inside	inside	\N
3680	2506	1	cruise	cruise	\N
3681	2507	1	clue	clue	\N
3682	2508	1	basil	basil	\N
3683	2509	1	coffee	coffee	\N
3684	2510	1	mission	mission	\N
3685	2511	1	crime	crime	\N
3686	2511	2	felony	felony	\N
3687	2512	1	criminal	criminal	\N
3688	2513	1	jam	jam	\N
3689	2514	1	whether	whether	\N
3690	2515	1	whisker	whisker	\N
3691	2516	1	condition (requirement; stipulation)	condition	requirement; stipulation
3692	2517	1	canoe	canoe	\N
3693	2518	1	spray	spray	\N
3694	2519	1	finish	finish	\N
3695	2519	2	complete	complete	\N
3696	2520	1	end	end	\N
3697	2521	1	final	final	\N
3698	2522	1	finally	finally	\N
3699	2523	1	awake	awake	\N
3700	2523	2	aware	aware	\N
3701	2523	3	conscious	conscious	\N
3702	2524	1	classic	classic	\N
3703	2525	1	case	case	\N
3704	2525	2	event (occurrence)	event	occurrence
3705	2525	3	incident	incident	\N
3706	2526	1	pour	pour	\N
3707	2527	1	genetics	genetics	\N
3708	2528	1	potion	potion	\N
3709	2528	2	elixir	elixir	\N
3710	2529	1	protest	protest	\N
3711	2529	2	resist	resist	\N
3712	2529	3	complain	complain	\N
3713	2530	1	allergy	allergy	\N
3714	2531	1	dial	dial	\N
3715	2532	1	copy	copy	\N
3716	2532	2	imitate	imitate	\N
3717	2532	3	replicate	replicate	\N
3718	2533	1	moss	moss	\N
3719	2534	1	monitor	monitor	\N
3720	2535	1	recommend	recommend	\N
3721	2535	2	advise	advise	\N
3722	2535	3	endorse	endorse	\N
3723	2536	1	weight	weight	\N
3724	2536	2	leverage	leverage	\N
3725	2537	1	weigh	weigh	\N
3726	2538	1	display	display	\N
3727	2538	2	advertise	advertise	\N
3728	2538	3	reveal	reveal	\N
3729	2539	1	family (children and parents)	family	children and parents
3730	2539	2	family (related by blood)	family	related by blood
3731	2540	1	inn	inn	\N
3732	2540	2	lodge	lodge	\N
3733	2541	1	restrain	restrain	\N
3734	2542	1	wedge	wedge	\N
3735	2543	1	bath	bath	\N
3736	2544	1	neck	neck	\N
3737	2544	2	collar	collar	\N
3738	2545	1	signal	signal	\N
3739	2545	2	alarm	alarm	\N
3740	2545	3	siren	siren	\N
3741	2546	1	trumpet	trumpet	\N
3742	2547	1	alibi	alibi	\N
3743	2548	1	be (exist)	be	exist
3744	2549	1	lunch	lunch	\N
3745	2550	1	span	span	\N
3746	2551	1	bitch	bitch	\N
3747	2552	1	article (text)	article	text
3748	2553	1	face	face	\N
3749	2553	2	forehead	forehead	\N
3750	2553	3	brow	brow	\N
3751	2553	4	front	front	\N
3752	2553	5	character	character	\N
3753	2553	6	persona	persona	\N
3754	2553	7	facade	facade	\N
3755	2553	8	surface	surface	\N
3756	2554	1	prestige	prestige	\N
3757	2555	1	oven	oven	\N
3758	2556	1	edge	edge	\N
3759	2556	2	verge	verge	\N
3760	2557	1	nucleus	nucleus	\N
3761	2558	1	more	more	\N
3762	2559	1	air	air	\N
3763	2559	2	gas	gas	\N
3764	2559	3	atmosphere	atmosphere	\N
3765	2559	4	breeze	breeze	\N
3766	2559	5	weather	weather	\N
3767	2560	1	miss (long for)	miss	long for
3768	2561	1	cow	cow	\N
3769	2562	1	nurse	nurse	\N
3770	2563	1	date	date	\N
3771	2563	2	go out	go out	\N
3772	2563	3	escort	escort	\N
3773	2564	1	compassion	compassion	\N
3774	2564	2	empathy	empathy	\N
3775	2565	1	train	train	\N
3776	2566	1	you	you	\N
3777	2567	1	stable	stable	\N
3778	2568	1	mattress	mattress	\N
3779	2568	2	cushion	cushion	\N
3780	2569	1	everything	everything	\N
3781	2570	1	hawk	hawk	\N
3782	2571	1	bankrupt	bankrupt	\N
3783	2571	2	broke	broke	\N
3784	2572	1	curious	curious	\N
3785	2573	1	nerve	nerve	\N
3786	2574	1	excitement	excitement	\N
3787	2575	1	excite	excite	\N
3788	2576	1	fire (from job)	fire	from job
3789	2576	2	discharge	discharge	\N
3790	2577	1	throughout	throughout	\N
3791	2578	1	torso	torso	\N
3792	2579	1	wave (ocean)	wave	ocean
3793	2579	2	surge	surge	\N
3794	2580	1	stare	stare	\N
3795	2580	2	glare	glare	\N
3796	2581	1	army	army	\N
3797	2581	2	military	military	\N
3798	2582	1	trillion	trillion	\N
3799	2583	1	pick	pick	\N
3800	2584	1	most	most	\N
3801	2585	1	vase	vase	\N
3802	2585	2	urn	urn	\N
3803	2586	1	wash	wash	\N
3804	2586	2	rinse	rinse	\N
3805	2587	1	average	average	\N
3806	2588	1	recession	recession	\N
3807	2589	1	quality	quality	\N
3808	2590	1	essence	essence	\N
3809	2591	1	mathematics	mathematics	\N
3810	2592	1	snatch	snatch	\N
3811	2593	1	right	right	\N
3812	2593	2	correct	correct	\N
3813	2593	3	true	true	\N
3814	2593	4	appropriate	appropriate	\N
3815	2593	5	honest	honest	\N
3816	2593	6	pure	pure	\N
3817	2593	7	sincere	sincere	\N
3818	2593	8	clean	clean	\N
3819	2593	9	earnest	earnest	\N
3820	2594	1	imagine	imagine	\N
3821	2595	1	divert	divert	\N
3822	2595	2	distract	distract	\N
3823	2596	1	seaweed	seaweed	\N
3824	2597	1	bubble	bubble	\N
3825	2598	1	oath	oath	\N
3826	2599	1	elk	elk	\N
3827	2600	1	silver	silver	\N
3828	2600	2	money	money	\N
3829	2600	3	coin	coin	\N
3830	2601	1	break	break	\N
3831	2601	2	shatter	shatter	\N
3832	2601	3	smash	smash	\N
3833	2601	4	split	split	\N
3834	2601	5	destroy	destroy	\N
3835	2601	6	divide	divide	\N
3836	2602	1	invite	invite	\N
3837	2603	1	broken	broken	\N
3838	2604	1	pea	pea	\N
3839	2605	1	post	post	\N
3840	2606	1	cone	cone	\N
3841	2607	1	reservation	reservation	\N
3842	2608	1	reserve	reserve	\N
3843	2609	1	criteria	criteria	\N
3844	2610	1	bill	bill	\N
3845	2610	2	check	check	\N
3846	2611	1	victim	victim	\N
3847	2612	1	everybody	everybody	\N
3848	2613	1	down	down	\N
3849	2614	1	dusk	dusk	\N
3850	2615	1	sway	sway	\N
3851	2615	2	convince	convince	\N
3852	2616	1	peach	peach	\N
3853	2617	1	door	door	\N
3854	2618	1	gravel	gravel	\N
3855	2619	1	acid	acid	\N
3856	2620	1	chasm	chasm	\N
3857	2621	1	row	row	\N
3858	2622	1	manner	manner	\N
3859	2623	1	feign	feign	\N
3860	2624	1	tear	tear	\N
3861	2624	2	rip	rip	\N
3862	2625	1	pose	pose	\N
3863	2626	1	tragedy	tragedy	\N
3864	2627	1	belief	belief	\N
3865	2628	1	applaud	applaud	\N
3866	2628	2	cheer	cheer	\N
3867	2628	3	hail	hail	\N
3868	2629	1	luxury	luxury	\N
3869	2630	1	pocket	pocket	\N
3870	2631	1	believe	believe	\N
3871	2632	1	no	no	\N
3872	2633	1	discharge	discharge	\N
3873	2633	2	excuse	excuse	\N
3874	2634	1	master	master	\N
3875	2634	2	boss	boss	\N
3876	2635	1	breed	breed	\N
3877	2636	1	supervise	supervise	\N
3878	2637	1	gang	gang	\N
3879	2638	1	channel (of water)	channel	of water
3880	2638	2	artery	artery	\N
3881	2639	1	listen	listen	\N
3882	2640	1	robe	robe	\N
3883	2640	2	gown	gown	\N
3884	2641	1	education	education	\N
3885	2642	1	well	well	\N
3886	2643	1	subtle	subtle	\N
3887	2643	2	elusive	elusive	\N
3888	2644	1	jewel	jewel	\N
3889	2644	2	gem	gem	\N
3890	2645	1	file	file	\N
3891	2645	2	folder	folder	\N
3892	2645	3	record (written account)	record	written account
3893	2646	1	candidate	candidate	\N
3894	2647	1	gather	gather	\N
3895	2647	2	assemble	assemble	\N
3896	2647	3	accumulate	accumulate	\N
3897	2648	1	doubt	doubt	\N
3898	2649	1	nostril	nostril	\N
3899	2650	1	native	native	\N
3900	2651	1	blur	blur	\N
3901	2652	1	stun	stun	\N
3902	2653	1	transcend	transcend	\N
3903	2654	1	dark	dark	\N
3904	2655	1	bless	bless	\N
3905	2656	1	smell (emit odor)	smell	emit odor
3906	2656	2	stink	stink	\N
3907	2657	1	withdraw	withdraw	\N
3908	2657	2	take out	take out	\N
3909	2658	1	fuzzy	fuzzy	\N
3910	2659	1	wallet	wallet	\N
3911	2660	1	tab	tab	\N
3912	2661	1	kiss	kiss	\N
3913	2662	1	confidence	confidence	\N
3914	2663	1	empty	empty	\N
3915	2663	2	naked	naked	\N
3916	2663	3	nude	nude	\N
3917	2664	1	cleavage	cleavage	\N
3918	2665	1	onto	onto	\N
3919	2666	1	fancy	fancy	\N
3920	2667	1	go	go	\N
3921	2667	2	leave (depart)	leave	depart
3922	2668	1	fly	fly	\N
3923	2669	1	fort	fort	\N
3924	2670	1	spring (season)	spring	season
3925	2671	1	investigate	investigate	\N
3926	2671	2	inspect	inspect	\N
3927	2671	3	interrogate	interrogate	\N
3928	2671	4	probe	probe	\N
3929	2672	1	usher	usher	\N
3930	2673	1	owe	owe	\N
3931	2674	1	handsome	handsome	\N
3932	2675	1	heel	heel	\N
3933	2676	1	bottom (lowest part)	bottom	lowest part
3934	2676	2	buttocks	buttocks	\N
3935	2677	1	hop	hop	\N
3936	2678	1	after	after	\N
3937	2679	1	tenant	tenant	\N
3938	2680	1	left	left	\N
3939	2681	1	scope	scope	\N
3940	2681	2	extent	extent	\N
3941	2682	1	drought	drought	\N
3942	2683	1	only	only	\N
3943	2684	1	evening	evening	\N
3944	2685	1	support	support	\N
3945	2685	2	brace	brace	\N
3946	2685	3	justify	justify	\N
3947	2685	4	advocate	advocate	\N
3948	2685	5	reinforce	reinforce	\N
3949	2686	1	support	support	\N
3950	2687	1	rice	rice	\N
3951	2687	2	grain	grain	\N
3952	2688	1	stoke	stoke	\N
3953	2689	1	lottery	lottery	\N
3954	2690	1	liver	liver	\N
3955	2691	1	meal	meal	\N
3956	2691	2	feast	feast	\N
3957	2691	3	festival	festival	\N
3958	2691	4	picnic	picnic	\N
3959	2692	1	restaurant	restaurant	\N
3960	2693	1	storm	storm	\N
3961	2693	2	hurricane	hurricane	\N
3962	2693	3	turmoil	turmoil	\N
3963	2694	1	information	information	\N
3964	2694	2	data	data	\N
3965	2695	1	soul	soul	\N
3966	2696	1	bug	bug	\N
3967	2696	2	insect	insect	\N
3968	2697	1	curse	curse	\N
3969	2698	1	stalemate	stalemate	\N
3970	2699	1	contact	contact	\N
3971	2700	1	bait	bait	\N
3972	2701	1	gray	gray	\N
3973	2702	1	ambassador	ambassador	\N
3974	2703	1	burger	burger	\N
3975	2704	1	spit	spit	\N
3976	2705	1	net	net	\N
3977	2706	1	away	away	\N
3978	2707	1	gene	gene	\N
3979	2708	1	pearl	pearl	\N
3980	2709	1	hundred	hundred	\N
3981	2710	1	he	he	\N
3982	2710	2	it (m.)	it	m.
3983	2711	1	pastry	pastry	\N
3984	2712	1	melody	melody	\N
3985	2712	2	tune	tune	\N
3986	2713	1	hide	hide	\N
3987	2713	2	protect	protect	\N
3988	2714	1	maid	maid	\N
3989	2715	1	phrase	phrase	\N
3990	2716	1	insist	insist	\N
3991	2717	1	grill	grill	\N
3992	2717	2	barbecue	barbecue	\N
3993	2718	1	party	party	\N
3994	2719	1	soil	soil	\N
3995	2720	1	dairy	dairy	\N
3996	2721	1	smoke	smoke	\N
3997	2721	2	cloud	cloud	\N
3998	2721	3	dust	dust	\N
3999	2722	1	temporary	temporary	\N
4000	2722	2	brief	brief	\N
4001	2723	1	dirt	dirt	\N
4002	2723	2	pornography	pornography	\N
4003	2724	1	while	while	\N
4004	2725	1	parlor	parlor	\N
4005	2725	2	salon	salon	\N
4006	2726	1	talent	talent	\N
4007	2727	1	worm	worm	\N
4008	2728	1	female	female	\N
4009	2729	1	extinct	extinct	\N
4010	2730	1	packet	packet	\N
4011	2731	1	mold	mold	\N
4012	2732	1	diner	diner	\N
4013	2733	1	stay	stay	\N
4014	2734	1	extinguish	extinguish	\N
4015	2734	2	put out	put out	\N
4016	2735	1	luggage	luggage	\N
4017	2735	2	baggage	baggage	\N
4018	2736	1	sermon	sermon	\N
4019	2737	1	automatic	automatic	\N
4020	2738	1	off	off	\N
4021	2739	1	ban	ban	\N
4022	2739	2	prohibit	prohibit	\N
4023	2739	3	restrict	restrict	\N
4024	2739	4	veto	veto	\N
4025	2740	1	what	what	\N
4026	2741	1	what	what	\N
4027	2742	1	melt	melt	\N
4028	2742	2	dissolve	dissolve	\N
4029	2743	1	south	south	\N
4030	2744	1	current	current	\N
4031	2744	2	wave (ocean)	wave	ocean
4032	2745	1	abandon	abandon	\N
4033	2745	2	desert	desert	\N
4034	2745	3	evacuate	evacuate	\N
4035	2746	1	tent	tent	\N
4036	2746	2	camp	camp	\N
4037	2747	1	spear	spear	\N
4038	2747	2	lance	lance	\N
4039	2747	3	pike	pike	\N
4040	2748	1	discourse	discourse	\N
4041	2749	1	spa (mineral spring)	spa	mineral spring
4042	2750	1	shell	shell	\N
4043	2751	1	review	review	\N
4044	2751	2	analyze	analyze	\N
4045	2752	1	always	always	\N
4046	2752	2	all the time	all the time	\N
4047	2752	3	forever	forever	\N
4048	2753	1	fry	fry	\N
4049	2753	2	simmer	simmer	\N
4050	2754	1	ink	ink	\N
4051	2755	1	nest	nest	\N
4052	2756	1	counter (flat; elevated surface)	counter	flat; elevated surface
4053	2757	1	credit (recognition)	credit	recognition
4054	2758	1	behind	behind	\N
4055	2758	2	back	back	\N
4056	2759	1	test	test	\N
4057	2760	1	kitchen	kitchen	\N
4058	2760	2	cuisine	cuisine	\N
4059	2761	1	distort	distort	\N
4060	2762	1	water	water	\N
4061	2762	2	rain	rain	\N
4062	2762	3	shower	shower	\N
4063	2763	1	theater	theater	\N
4064	2764	1	glass	glass	\N
4065	2765	1	glasses	glasses	\N
4066	2766	1	device	device	\N
4067	2766	2	appliance	appliance	\N
4068	2766	3	gadget	gadget	\N
4069	2766	4	fixture	fixture	\N
4070	2767	1	sand	sand	\N
4071	2767	2	shore	shore	\N
4072	2768	1	age	age	\N
4073	2769	1	throw	throw	\N
4074	2769	2	hurl	hurl	\N
4075	2769	3	cast	cast	\N
4076	2769	4	propel	propel	\N
4077	2770	1	debate	debate	\N
4078	2771	1	spur	spur	\N
4079	2772	1	main	main	\N
4080	2772	2	premier	premier	\N
4081	2773	1	bullet	bullet	\N
4082	2774	1	dub	dub	\N
4083	2775	1	pump	pump	\N
4084	2776	1	rule	rule	\N
4085	2776	2	reign	reign	\N
4086	2776	3	dominate	dominate	\N
4087	2777	1	ruler	ruler	\N
4088	2778	1	stress	stress	\N
4089	2779	1	suggest	suggest	\N
4090	2779	2	hint	hint	\N
4091	2779	3	imply	imply	\N
4092	2779	4	remind	remind	\N
4093	2780	1	hint	hint	\N
4094	2781	1	push	push	\N
4095	2781	2	shove	shove	\N
4096	2781	3	grow	grow	\N
4097	2781	4	press	press	\N
4098	2781	5	propel	propel	\N
4099	2781	6	hurl	hurl	\N
4100	2782	1	footprint	footprint	\N
4101	2783	1	illustrate	illustrate	\N
4102	2783	2	manifest	manifest	\N
4103	2784	1	shrug	shrug	\N
4104	2785	1	advice	advice	\N
4105	2786	1	sex	sex	\N
4106	2787	1	image	image	\N
4107	2787	2	appearance (looks)	appearance	looks
4108	2788	1	youth	youth	\N
4109	2789	1	hire	hire	\N
4110	2789	2	rent	rent	\N
4111	2789	3	recruit	recruit	\N
4112	2790	1	scatter	scatter	\N
4113	2791	1	send	send	\N
4114	2791	2	transfer	transfer	\N
4115	2792	1	where	where	\N
4116	2793	1	disgust	disgust	\N
4117	2794	1	currency	currency	\N
4118	2795	1	night	night	\N
4119	2796	1	midnight	midnight	\N
4120	2797	1	virus	virus	\N
4121	2798	1	dine	dine	\N
4122	2799	1	topic	topic	\N
4123	2799	2	theme	theme	\N
4124	2800	1	gauge	gauge	\N
4125	2801	1	posture (bodily position)	posture	bodily position
4126	2802	1	thread	thread	\N
4127	2802	2	strand	strand	\N
4128	2803	1	set up	set up	\N
4129	2804	1	cigarette	cigarette	\N
4130	2804	2	cigar	cigar	\N
4131	2805	1	close	close	\N
4132	2805	2	accurate	accurate	\N
4133	2806	1	chain	chain	\N
4134	2806	2	link	link	\N
4135	2807	1	necklace	necklace	\N
4136	2808	1	due	due	\N
4137	2809	1	near	near	\N
4138	2810	1	wrist	wrist	\N
4139	2811	1	excrement	excrement	\N
4140	2811	2	sewage	sewage	\N
4141	2812	1	balance	balance	\N
4142	2813	1	arm	arm	\N
4143	2814	1	grid	grid	\N
4144	2815	1	chick (girl)	chick	girl
4145	2816	1	including	including	\N
4146	2817	1	wet	wet	\N
4147	2817	2	damp	damp	\N
4148	2817	3	moist	moist	\N
4149	2818	1	millennium	millennium	\N
4150	2819	1	remark	remark	\N
4151	2820	1	eagle	eagle	\N
4152	2821	1	plane	plane	\N
4153	2822	1	lump	lump	\N
4154	2823	1	pact	pact	\N
4155	2824	1	antique	antique	\N
4156	2825	1	recycle	recycle	\N
4157	2826	1	accuse	accuse	\N
4158	2827	1	refer	refer	\N
4159	2827	2	attribute	attribute	\N
4160	2828	1	fade	fade	\N
4161	2828	2	evaporate	evaporate	\N
4162	2829	1	lock	lock	\N
4163	2830	1	key	key	\N
4164	2831	1	locksmith	locksmith	\N
4165	2832	1	effect	effect	\N
4166	2833	1	snake	snake	\N
4167	2834	1	sink	sink	\N
4168	2835	1	who	who	\N
4169	2836	1	us	us	\N
4170	2837	1	fairy	fairy	\N
4171	2838	1	behavior	behavior	\N
4172	2839	1	action (movement)	action	movement
4173	2840	1	trade	trade	\N
4174	2841	1	cane	cane	\N
4175	2842	1	forget	forget	\N
4176	2842	2	ignore	ignore	\N
4177	2842	3	overlook	overlook	\N
4178	2843	1	minute	minute	\N
4179	2844	1	crush	crush	\N
4180	2844	2	grind	grind	\N
4181	2844	3	crumble	crumble	\N
4182	2845	1	gorgeous	gorgeous	\N
4183	2845	2	handsome	handsome	\N
4184	2846	1	how	how	\N
4185	2847	1	place	place	\N
4186	2847	2	location	location	\N
4187	2847	3	point	point	\N
4188	2847	4	position (location)	position	location
4189	2848	1	place	place	\N
4190	2849	1	aunt	aunt	\N
4191	2850	1	germ	germ	\N
4192	2850	2	bacteria	bacteria	\N
4193	2851	1	above	above	\N
4194	2852	1	parliament	parliament	\N
4195	2853	1	engine	engine	\N
4196	2853	2	motor	motor	\N
4197	2854	1	mirror	mirror	\N
4198	2855	1	mistress	mistress	\N
4199	2856	1	music	music	\N
4200	2857	1	slave	slave	\N
4201	2857	2	servant	servant	\N
4202	2858	1	existence	existence	\N
4203	2859	1	rare	rare	\N
4204	2859	2	funny	funny	\N
4205	2860	1	gas	gas	\N
4206	2861	1	cut	cut	\N
4207	2861	2	snip	snip	\N
4208	2861	3	tear	tear	\N
4209	2861	4	rip	rip	\N
4210	2862	1	cut	cut	\N
4211	2863	1	rate	rate	\N
4212	2864	1	rate	rate	\N
4213	2865	1	example	example	\N
4214	2866	1	orphan	orphan	\N
4215	2867	1	nose	nose	\N
4216	2868	1	beak	beak	\N
4217	2869	1	scared	scared	\N
4218	2869	2	afraid	afraid	\N
4219	2870	1	supervisor	supervisor	\N
4220	2871	1	terror	terror	\N
4221	2872	1	publish	publish	\N
4222	2873	1	wipe	wipe	\N
4223	2874	1	safe	safe	\N
4224	2875	1	fact	fact	\N
4225	2876	1	pain	pain	\N
4226	2876	2	wound	wound	\N
4227	2877	1	large	large	\N
4228	2877	2	huge	huge	\N
4229	2878	1	opinion	opinion	\N
4230	2879	1	budget	budget	\N
4231	2880	1	terminate	terminate	\N
4232	2881	1	alongside	alongside	\N
4233	2881	2	as well as	as well as	\N
4234	2882	1	polish	polish	\N
4235	2882	2	shine	shine	\N
4236	2883	1	hat	hat	\N
4237	2884	1	insult	insult	\N
4238	2884	2	offend	offend	\N
4239	2885	1	offensive	offensive	\N
4240	2886	1	king	king	\N
4241	2886	2	emperor	emperor	\N
4242	2887	1	fountain	fountain	\N
4243	2888	1	spring (coil)	spring	coil
4244	2889	1	very	very	\N
4245	2889	2	really	really	\N
4246	2889	3	pretty	pretty	\N
4247	2890	1	north	north	\N
4248	2891	1	small	small	\N
4249	2891	2	little	little	\N
4250	2891	3	miniature	miniature	\N
4251	2891	4	narrow	narrow	\N
4252	2892	1	holiday	holiday	\N
4253	2892	2	vacation	vacation	\N
4254	2893	1	attic	attic	\N
4255	2894	1	service	service	\N
4256	2895	1	treatment	treatment	\N
4257	2896	1	fury	fury	\N
4258	2897	1	bend	bend	\N
4259	2897	2	fold	fold	\N
4260	2898	1	innovate	innovate	\N
4261	2899	1	resemble	resemble	\N
4262	2900	1	arena	arena	\N
4263	2900	2	stadium	stadium	\N
4264	2901	1	poem	poem	\N
4265	2902	1	poet	poet	\N
4266	2903	1	sewage	sewage	\N
4267	2904	1	propaganda	propaganda	\N
4268	2905	1	noise	noise	\N
4269	2906	1	address	address	\N
4270	2907	1	side	side	\N
4271	2908	1	permission	permission	\N
4272	2909	1	pass	pass	\N
4273	2909	2	happen	happen	\N
4274	2909	3	occur	occur	\N
4275	2909	4	expire	expire	\N
4276	2909	5	excel	excel	\N
4277	2910	1	priority	priority	\N
4278	2911	1	chief	chief	\N
4279	2912	1	shave	shave	\N
4280	2912	2	trim	trim	\N
4281	2912	3	skim	skim	\N
4282	2913	1	important	important	\N
4283	2914	1	elevate	elevate	\N
4284	2915	1	elevation	elevation	\N
4285	2916	1	eyeball	eyeball	\N
4286	2917	1	warrant	warrant	\N
4287	2918	1	old	old	\N
4288	2918	2	mature	mature	\N
4289	2918	3	ripe	ripe	\N
4290	2919	1	ancient	ancient	\N
4291	2920	1	toilet	toilet	\N
4292	2921	1	professor	professor	\N
4293	2922	1	dust	dust	\N
4294	2922	2	powder	powder	\N
4295	2923	1	pay	pay	\N
4296	2923	2	spend	spend	\N
4297	2924	1	fracture	fracture	\N
4298	2925	1	out	out	\N
4299	2926	1	arrow (weapon)	arrow	weapon
4300	2926	2	arrow (sign)	arrow	sign
4301	2927	1	tailor	tailor	\N
4302	2928	1	landlord	landlord	\N
4303	2929	1	far	far	\N
4304	2930	1	host	host	\N
4305	2931	1	look	look	\N
4306	2931	2	appearance (looks)	appearance	looks
4307	2932	1	species	species	\N
4308	2933	1	massacre	massacre	\N
4309	2933	2	genocide	genocide	\N
4310	2934	1	constellation	constellation	\N
4311	2935	1	painting	painting	\N
4312	2936	1	knock	knock	\N
4313	2937	1	gravity	gravity	\N
4314	2938	1	ask (invite)	ask	invite
4315	2939	1	honor	honor	\N
4316	2939	2	pride	pride	\N
4317	2940	1	decision	decision	\N
4318	2941	1	agreement	agreement	\N
4319	2942	1	preparation	preparation	\N
4320	2943	1	graze (touch)	graze	touch
4321	2943	2	skim	skim	\N
4322	2944	1	elite	elite	\N
4323	2945	1	thought	thought	\N
4324	2946	1	analysis	analysis	\N
4325	2947	1	exam	exam	\N
4326	2948	1	control	control	\N
4327	2949	1	skate	skate	\N
4328	2950	1	eager	eager	\N
4329	2951	1	involve	involve	\N
4330	2951	2	entail	entail	\N
4331	2952	1	waste	waste	\N
4332	2953	1	pleasure	pleasure	\N
4333	2954	1	appearance (act of appearing)	appearance	act of appearing
4334	2955	1	feeling	feeling	\N
4335	2956	1	description	description	\N
4336	2957	1	intervention	intervention	\N
4337	2958	1	keep (not return)	keep	not return
4338	2959	1	proof	proof	\N
4339	2960	1	choice	choice	\N
4340	2961	1	protection	protection	\N
4341	2962	1	request	request	\N
4342	2963	1	discovery	discovery	\N
4343	2964	1	growth	growth	\N
4344	2965	1	arrival	arrival	\N
4345	2966	1	memory	memory	\N
4346	2967	1	recognition	recognition	\N
4347	2968	1	explanation	explanation	\N
4348	2969	1	appreciate	appreciate	\N
4349	2970	1	circulation	circulation	\N
4350	2971	1	then	then	\N
4351	2972	1	reflection	reflection	\N
4352	2973	1	study	study	\N
4353	2974	1	cost	cost	\N
4354	2975	1	response	response	\N
4355	2976	1	settlement (village)	settlement	village
4356	2977	1	start	start	\N
4357	2977	2	beginning	beginning	\N
4358	2978	1	victory	victory	\N
4359	2979	1	atom	atom	\N
4360	2980	1	argument	argument	\N
4361	2981	1	clash	clash	\N
4362	2982	1	death	death	\N
4363	2983	1	hearing	hearing	\N
4364	2984	1	entrance	entrance	\N
4365	2985	1	emphasis	emphasis	\N
4366	2986	1	atmosphere	atmosphere	\N
4367	2986	2	mood	mood	\N
4368	2987	1	report	report	\N
4369	2988	1	report	report	\N
4370	2989	1	affection	affection	\N
4371	2990	1	repetition	repetition	\N
4372	2991	1	movement	movement	\N
4373	2991	2	motion	motion	\N
4374	2992	1	similar	similar	\N
4375	2993	1	suit	suit	\N
4376	2993	2	costume	costume	\N
4377	2994	1	election	election	\N
4378	2995	1	value	value	\N
4379	2996	1	loss	loss	\N
4380	2997	1	slope	slope	\N
4381	2997	2	slant	slant	\N
4382	2997	3	bank (river)	bank	river
4383	2998	1	return	return	\N
4384	2999	1	defense	defense	\N
4385	3000	1	blend	blend	\N
4386	3001	1	lazy	lazy	\N
4387	3002	1	accessory	accessory	\N
4388	3002	2	fixture	fixture	\N
4389	3003	1	frequent	frequent	\N
4390	3004	1	boot	boot	\N
4391	3005	1	breakfast	breakfast	\N
4392	3006	1	advertisement	advertisement	\N
4393	3007	1	pause	pause	\N
4394	3007	2	halt	halt	\N
4395	3008	1	discussion	discussion	\N
4396	3009	1	destruction	destruction	\N
4397	3010	1	division	division	\N
4398	3011	1	kiss	kiss	\N
4399	3012	1	flight	flight	\N
4400	3013	1	suggestion	suggestion	\N
4401	3014	1	pressure	pressure	\N
4402	3015	1	during	during	\N
4403	3016	1	these	these	\N
4404	3017	1	those	those	\N
4405	3018	1	another	another	\N
4406	3019	1	another	another	\N
4407	3020	1	anyone	anyone	\N
4408	3021	1	each other, one another	each other, one another	\N
4409	3022	1	whom	whom	\N
4410	3023	1	mine	mine	\N
4411	3024	1	yours (singular), thine	yours , thine	singular
4412	3025	1	his	his	\N
4413	3026	1	hers	hers	\N
4414	3027	1	ours	ours	\N
4415	3028	1	yours (plural), y'all's	yours , y'all's	plural
4416	3029	1	theirs	theirs	\N
4417	3030	1	myself	myself	\N
4418	3031	1	yourself (singular), thine self	yourself , thine self	singular
4419	3032	1	himself	himself	\N
4420	3033	1	herself	herself	\N
4421	3034	1	ourselves	ourselves	\N
4422	3035	1	yourselves	yourselves	\N
4423	3036	1	themselves	themselves	\N
4424	3037	1	shall	shall	\N
\.


--
-- Data for Name: sense_embedding; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.sense_embedding (sense_id, model, embed_text, embedding) FROM stdin;
\.


--
-- Name: derivation_derivation_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.derivation_derivation_id_seq', 347, true);


--
-- Name: dim_model_model_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.dim_model_model_id_seq', 1, false);


--
-- Name: dim_prompt_prompt_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.dim_prompt_prompt_id_seq', 1, false);


--
-- Name: fact_translation_translation_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.fact_translation_translation_id_seq', 1, false);


--
-- Name: grammar_rule_rule_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.grammar_rule_rule_id_seq', 68, true);


--
-- Name: lang_lang_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.lang_lang_id_seq', 1, true);


--
-- Name: lexeme_lexeme_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.lexeme_lexeme_id_seq', 3037, true);


--
-- Name: sense_sense_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.sense_sense_id_seq', 4424, true);


--
-- Name: derivation derivation_derived_lexeme_id_english_head_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.derivation
    ADD CONSTRAINT derivation_derived_lexeme_id_english_head_key UNIQUE (derived_lexeme_id, english_head);


--
-- Name: derivation_part derivation_part_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.derivation_part
    ADD CONSTRAINT derivation_part_pkey PRIMARY KEY (derivation_id, part_order);


--
-- Name: derivation derivation_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.derivation
    ADD CONSTRAINT derivation_pkey PRIMARY KEY (derivation_id);


--
-- Name: dim_date dim_date_day_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_date
    ADD CONSTRAINT dim_date_day_key UNIQUE (day);


--
-- Name: dim_date dim_date_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_date
    ADD CONSTRAINT dim_date_pkey PRIMARY KEY (date_key);


--
-- Name: dim_model dim_model_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_model
    ADD CONSTRAINT dim_model_pkey PRIMARY KEY (model_id);


--
-- Name: dim_model dim_model_provider_model_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_model
    ADD CONSTRAINT dim_model_provider_model_name_key UNIQUE (provider, model_name);


--
-- Name: dim_prompt dim_prompt_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_prompt
    ADD CONSTRAINT dim_prompt_pkey PRIMARY KEY (prompt_id);


--
-- Name: dim_prompt dim_prompt_version_template_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_prompt
    ADD CONSTRAINT dim_prompt_version_template_hash_key UNIQUE (version, template_hash);


--
-- Name: fact_translation fact_translation_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_translation
    ADD CONSTRAINT fact_translation_pkey PRIMARY KEY (translation_id);


--
-- Name: grammar_rule grammar_rule_lang_id_rule_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grammar_rule
    ADD CONSTRAINT grammar_rule_lang_id_rule_key_key UNIQUE (lang_id, rule_key);


--
-- Name: grammar_rule grammar_rule_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grammar_rule
    ADD CONSTRAINT grammar_rule_pkey PRIMARY KEY (rule_id);


--
-- Name: lang lang_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lang
    ADD CONSTRAINT lang_code_key UNIQUE (code);


--
-- Name: lang lang_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lang
    ADD CONSTRAINT lang_pkey PRIMARY KEY (lang_id);


--
-- Name: lexeme lexeme_lang_id_source_row_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lexeme
    ADD CONSTRAINT lexeme_lang_id_source_row_hash_key UNIQUE (lang_id, source_row_hash);


--
-- Name: lexeme lexeme_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lexeme
    ADD CONSTRAINT lexeme_pkey PRIMARY KEY (lexeme_id);


--
-- Name: pos pos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pos
    ADD CONSTRAINT pos_pkey PRIMARY KEY (pos_code);


--
-- Name: sense_embedding sense_embedding_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sense_embedding
    ADD CONSTRAINT sense_embedding_pkey PRIMARY KEY (sense_id, model);


--
-- Name: sense sense_lexeme_id_sense_order_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sense
    ADD CONSTRAINT sense_lexeme_id_sense_order_key UNIQUE (lexeme_id, sense_order);


--
-- Name: sense sense_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sense
    ADD CONSTRAINT sense_pkey PRIMARY KEY (sense_id);


--
-- Name: grammar_rule_doc_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX grammar_rule_doc_idx ON public.grammar_rule USING gin (doc jsonb_path_ops);


--
-- Name: grammar_rule_tags_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX grammar_rule_tags_idx ON public.grammar_rule USING gin (concept_tags);


--
-- Name: lexeme_ipa_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX lexeme_ipa_idx ON public.lexeme USING btree (lang_id, ipa);


--
-- Name: lexeme_pos_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX lexeme_pos_idx ON public.lexeme USING btree (lang_id, pos_code);


--
-- Name: lexeme_spelling_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX lexeme_spelling_idx ON public.lexeme USING btree (lang_id, spelling);


--
-- Name: sense_embedding_hnsw_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX sense_embedding_hnsw_idx ON public.sense_embedding USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: sense_gloss_norm_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX sense_gloss_norm_idx ON public.sense USING btree (gloss_norm);


--
-- Name: derivation derivation_derived_lexeme_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.derivation
    ADD CONSTRAINT derivation_derived_lexeme_id_fkey FOREIGN KEY (derived_lexeme_id) REFERENCES public.lexeme(lexeme_id) ON DELETE CASCADE;


--
-- Name: derivation_part derivation_part_base_lexeme_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.derivation_part
    ADD CONSTRAINT derivation_part_base_lexeme_id_fkey FOREIGN KEY (base_lexeme_id) REFERENCES public.lexeme(lexeme_id);


--
-- Name: derivation_part derivation_part_derivation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.derivation_part
    ADD CONSTRAINT derivation_part_derivation_id_fkey FOREIGN KEY (derivation_id) REFERENCES public.derivation(derivation_id) ON DELETE CASCADE;


--
-- Name: fact_translation fact_translation_date_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_translation
    ADD CONSTRAINT fact_translation_date_key_fkey FOREIGN KEY (date_key) REFERENCES public.dim_date(date_key);


--
-- Name: fact_translation fact_translation_lang_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_translation
    ADD CONSTRAINT fact_translation_lang_id_fkey FOREIGN KEY (lang_id) REFERENCES public.lang(lang_id);


--
-- Name: fact_translation fact_translation_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_translation
    ADD CONSTRAINT fact_translation_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.dim_model(model_id);


--
-- Name: fact_translation fact_translation_prompt_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_translation
    ADD CONSTRAINT fact_translation_prompt_id_fkey FOREIGN KEY (prompt_id) REFERENCES public.dim_prompt(prompt_id);


--
-- Name: grammar_rule grammar_rule_lang_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grammar_rule
    ADD CONSTRAINT grammar_rule_lang_id_fkey FOREIGN KEY (lang_id) REFERENCES public.lang(lang_id) ON DELETE CASCADE;


--
-- Name: lexeme lexeme_lang_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lexeme
    ADD CONSTRAINT lexeme_lang_id_fkey FOREIGN KEY (lang_id) REFERENCES public.lang(lang_id) ON DELETE CASCADE;


--
-- Name: lexeme lexeme_pos_code_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lexeme
    ADD CONSTRAINT lexeme_pos_code_fkey FOREIGN KEY (pos_code) REFERENCES public.pos(pos_code);


--
-- Name: sense_embedding sense_embedding_sense_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sense_embedding
    ADD CONSTRAINT sense_embedding_sense_id_fkey FOREIGN KEY (sense_id) REFERENCES public.sense(sense_id) ON DELETE CASCADE;


--
-- Name: sense sense_lexeme_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sense
    ADD CONSTRAINT sense_lexeme_id_fkey FOREIGN KEY (lexeme_id) REFERENCES public.lexeme(lexeme_id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--


