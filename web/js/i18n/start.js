// The starting points on the first screen (app/start.js): one line each, filled from the data by app/stories.js.
// {lens}, {industry} and every place name come from the data files; the numbers are formatted by format.js.
export default {
  en: {
    label: "Starting points",
    title: "Starting points",
    close: "Hide the starting points",
    reopen: "Show the starting points",
    risk: "Most at risk of extinction: {a} (index {av}). Least: {b} ({bv})",
    income: "{lens}: highest {a} {av}, lowest {b} {bv}",
    age: "{lens}: lowest share {a} {av}, highest {b} {bv}",
    vote: "{lens}: {a} {av}, {b} {bv}",
    specialty: "{a}: {lq} times the national share of jobs in {industry}",
    wonder: "Most visited: {a} {av}, then {b} {bv} ({year})",
    tip_lens: "{lens}: {unit}. Opens the lens and flies to {a}.",
    tip_city: "Opens {a}.",
    tip_wonder: "Flies to {a}.",
  },
  ko: {
    label: "둘러볼 곳",
    title: "둘러볼 곳",
    close: "둘러볼 곳 숨기기",
    reopen: "둘러볼 곳 다시 보기",
    risk: "소멸위험 가장 큰 {a} (지수 {av}), 가장 작은 {b} ({bv})",
    income: "{lens} 최고 {a} {av}, 최저 {b} {bv}",
    age: "{lens} 비율 최저 {a} {av}, 최고 {b} {bv}",
    vote: "{lens}: {a} {av}, {b} {bv}",
    specialty: "{a}: {industry} 종사자 비중이 전국의 {lq}배",
    wonder: "방문객 1위 {a} {av}명, 2위 {b} {bv}명 ({year}년)",
    tip_lens: "{lens}: {unit}. 렌즈를 켜고 {a} 쪽으로 이동해요.",
    tip_city: "{a} 정보를 열어요.",
    tip_wonder: "{a} 쪽으로 이동해요.",
  },
};
