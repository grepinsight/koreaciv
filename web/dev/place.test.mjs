// The one place that decides how a place is named. Run: node web/dev/place.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setLang } from "../js/i18n.js";
import { areaLine, cityFull, placeAlt, placeHtml, placeName, registerPlaces, shortStateName, stateShort } from "../js/place.js";

const world = JSON.parse(readFileSync(new URL("../data/world.json", import.meta.url), "utf8"));
const suwon = { name: "수원", name_en: "Suwon", full: "경기도 수원시", states: ["경기"] };
const seoul = { name: "서울", name_en: "Seoul", full: "서울특별시", states: ["서울"] };
const bare = { name: "이름없음", full: "어디 이름없음" };
registerPlaces(world);

setLang("ko");
assert.equal(placeName(suwon), "수원");
assert.equal(placeAlt(suwon), "", "Korean shows one name");
assert.equal(placeHtml(suwon), "수원");
assert.equal(cityFull(suwon), "경기도 수원시");
assert.equal(stateShort(world.states[8]), "경기");
assert.equal(areaLine({ county: "26380", state: "부산", fallback: "부산 사하구" }), "부산 사하구");

setLang("en");
assert.equal(placeName(suwon), "Suwon");
assert.equal(placeAlt(suwon), "수원", "English keeps the original for a reader who searches a Korean site");
assert.equal(placeHtml(suwon), 'Suwon <span class="alt-name" lang="ko">수원</span>');
assert.equal(cityFull(suwon), "Suwon, Gyeonggi-do");
assert.equal(cityFull(seoul), "Seoul", "a city that is its own 시도 is not named twice");
assert.equal(areaLine({ county: "26380", state: "부산", fallback: "부산 사하구" }), "Saha-gu, Busan");
assert.equal(areaLine({ county: "00000", state: "없음", fallback: "부산 사하구" }), "부산 사하구", "unknown codes keep the data's line");

// A place with no English name stays readable: its Korean name, once.
assert.equal(placeName(bare), "이름없음");
assert.equal(placeAlt(bare), "");
assert.equal(placeHtml(bare), "이름없음");
assert.equal(cityFull(bare), "어디 이름없음");
assert.equal(placeName(null), "");
assert.equal(placeHtml({ name: "<b>", name_en: "A&B" }), 'A&amp;B <span class="alt-name" lang="ko">&lt;b&gt;</span>');

const short = Object.fromEntries(world.states.map((s) => [s.abbr, stateShort(s)]));
assert.deepEqual(short, {
  서울: "Seoul", 부산: "Busan", 대구: "Daegu", 인천: "Incheon", 광주: "Gwangju", 대전: "Daejeon", 울산: "Ulsan", 세종: "Sejong",
  경기: "Gyeonggi", 충북: "Chungbuk", 충남: "Chungnam", 전남: "Jeonnam", 경북: "Gyeongbuk", 경남: "Gyeongnam", 제주: "Jeju",
  강원: "Gangwon", 전북: "Jeonbuk",
});
assert.equal(shortStateName("Jeollabuk-do"), "Jeonbuk");
assert.equal(shortStateName("Jeju Special Self-Governing Province"), "Jeju");
assert.equal(shortStateName("Busan Metropolitan City"), "Busan");
for (const s of world.states) assert.ok(stateShort(s).length <= 9, `${s.name_en} is short enough for a map label`);
assert.equal(stateShort({ abbr: "경기", name: "경기도" }), "경기", "no English name: the Korean short form");

console.log("place: names follow the language, 17 short 시도 names");
