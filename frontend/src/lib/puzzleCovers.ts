// Each row points to the public-scene illustration of one puzzle.
const sheets = import.meta.glob<string>("../assets/puzzle-covers/plate-*.webp", { eager: true, query: "?url", import: "default" });
const catalogue = [
  ["seven_minutes", "窗 楼"],
  ["eleven_years", "门 家"],
  ["two_of_everything", "拖鞋 牙膏 毛巾"],
  ["wait_till_it_fits", "大衣 衣柜"],
  ["three_bags", "袋"],
  ["the_cup", "杯"],
  ["jade_rubbing", "玉佩 双鱼"],
  ["well_of_noon", "井 井盖"],
  ["paper_ferry", "纸马 渡口"],
  ["silent_meter", "琴 琴房"],
  ["two_parcels", "相片 包裹"],
  ["floor_eight", "电梯 走廊"],
  ["return_ticket", "车票 站"],
  ["voicemail", "手机"],
  ["spare_key", "钥匙 窗台"],
  ["locked_greenhouse", "温室 水槽"],
  ["paper_umbrella", "伞 门廊"],
  ["breakfast_postcard", "粥 纸"],
  ["last_stretcher", "担架 山路"],
  ["copies_of_twilight", "照片 戏院"],
  ["ten_minutes_off_record", "裂缝 手机"],
  ["quiet_room_eighteen", "同意书 表格"],
  ["tomorrow_receipt", "鞋 存根"],
  ["borrowed_twilight", "石门 山"],
  ["funeral_witness", "录音机 门"],
  ["three_dry_alarms", "钟 湿纸 纸 柜"],
  ["empty_signoff", "空座 回执"],
  ["nightshift_slot_seventeen", "录音机 接线"],
  ["umbrella_for_one_more", "伞 长凳"],
  ["red_pulse_at_the_door", "门 红光"],
  ["two_names_at_workbench", "针 抽屉"],
  ["sealed_well", "井 被子 碗"],
  ["last_bus", "车 站牌"],
  ["the_third_minute", "剪刀 门槛"],
  ["night_watch", "钥匙 茶杯"],
  ["echo_valley", "峡谷 山"],
  ["paper_children", "纸人"],
  ["the_fourth_beat", "镜"],
  ["slow_reflection", "更簿 钟"],
  ["one_more_under_the_lamp", "粮仓 搪瓷杯"],
  ["the_weightless_badge", "洗衣房 工牌"],
  ["the_last_red_door", "盐仓 红门"],
  ["the_unclaimed_applause", "舞台 围巾"],
  ["winter_at_the_other_end", "隧道 铁轨 雪"],
  ["the_seventh_breakfast", "鸡蛋"],
  ["blank_track_five", "调音台 玻璃"],
  ["only_two_registered", "窗"],
  ["the_towel_on_the_gate", "毛巾 院门"],
  ["the_unmatched_luggage_claim", "箱 细绳"],
  ["from_the_eighth_bar", "谱架 谱"],
  ["before_the_credits_end", "影院 相框"],
  ["when_the_siren_stops", "小学 门口"],
  ["sixty_seconds_of_platform_three", "站台 雨棚"],
  ["second_slice_of_cake", "蛋糕 传菜口"],
  ["third_window", "交接 玻璃"],
  ["low_tide", "灯 礁"],
] as const;
const index = new Map<string, number>(catalogue.map(([id], i) => [id, i]));

export function coverFor(id?: string) {
  const i = id === undefined ? undefined : index.get(id);
  if (i === undefined) return null;
  const url = sheets[`../assets/puzzle-covers/plate-${Math.floor(i / 12) + 1}.webp`];
  return url ? { url, row: Math.floor((i % 12) / 4), column: i % 4 } : null;
}

export function depictsPublicClue(id: string, text: string) {
  const i = index.get(id);
  return i !== undefined && !!coverFor(id) && catalogue[i]?.[1].split(" ").some(word => text.includes(word));
}
