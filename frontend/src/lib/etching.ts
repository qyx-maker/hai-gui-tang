// Original relief prints. The 800 × 400 plate is cropped around its centre on the table.
// Only depict things a player can already see in the text, including on a close-up.
const ink = "#090e14", night = "#17242d", slate = "#344852", haze = "#758783";
const paper = "#decda7", light = "#f0dfba", red = "#ad362a", rust = "#581f21";

export function drawEtching(ctx: CanvasRenderingContext2D, id: string): boolean {
  // Seeded marks stay put between the thumbnail, the full scene and the detail view.
  let seed = 17;
  for (const ch of id) seed = (Math.imul(seed, 31) + ch.charCodeAt(0)) >>> 0;
  function roll(n: number) {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296 * n;
  }

  function block(color: string, x: number, y: number, w: number, h: number) {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  }
  function oval(color: string, x: number, y: number, rx: number, ry = rx) {
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
  }
  function cut(color: string, path: string, width = 0) {
    if (width) {
      ctx.lineWidth = width;
      ctx.strokeStyle = color;
      ctx.stroke(new Path2D(path));
    } else {
      ctx.fillStyle = color;
      ctx.fill(new Path2D(path));
    }
  }
  function stroke(color: string, x: number, y: number, u: number, v: number, width = 2) {
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(u, v);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }
  function at(x: number, y: number, angle: number, draw: () => void, scale = 1) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle);
    ctx.scale(scale, scale);
    draw();
    ctx.restore();
  }
  // Draw a tinted block and cut discontinuous parallel grooves along its grain.
  function hatch(color: string, path: string, grain = ink, step = 6, tilt = .42) {
    ctx.save();
    const mask = new Path2D(path);
    ctx.fillStyle = color;
    ctx.fill(mask);
    ctx.clip(mask);
    for (let y = -180; y < 600; y += step) {
      for (let x = -150; x < 840;) {
        const length = 15 + roll(125), v = y + roll(1.2) - x * tilt;
        stroke(grain, x, v, x + length, v - length * tilt, .4 + roll(step * .42));
        x += length + roll(14);
      }
    }
    ctx.restore();
  }
  function rain(snow = false) {
    for (let i = 0; i < 175; i++) {
      const x = roll(800), y = roll(400), n = roll(27);
      if (snow) oval(i % 3 ? haze : light, x, y, 1 + roll(2.8));
      else stroke(i % 4 ? haze : paper, x, y, x - n * .35, y + n, .3 + roll(1.1));
    }
  }
  function wood(y = 290) {
    cut(night, 'M0 ' + y + 'h800v400H0Z');
    for (let i = 0; i < 190; i++) {
      const x = roll(870) - 90, top = y + roll(400 - y);
      stroke(i % 5 ? slate : haze, x, top, x + roll(135), top + roll(3), roll(2));
    }
    stroke(haze, 0, y, 800, y, 3);
    for (let x = -800; x < 1600; x += 215) stroke(ink, (x + 400) / 2, y, x, 400, 6);
  }
  function room(lamp = true) {
    hatch(night, "M0 0H800V400H0Z", ink, 7, -.28);
    for (let i = 0; i < 30; i++) {
      const x = roll(800);
      block(slate, x, 0, 1 + roll(3), roll(275));
    }
    if (lamp) {
      hatch(slate, "M363 43L143 295H720L431 43", night, 5, .14);
      block(ink, 390, 0, 13, 30);
      oval(light, 397, 52, 28, 15);
      cut(ink, "M321 52L374 20H416L475 52Z");
      stroke(haze, 328, 50, 467, 50);
    }
    wood();
  }
  function dusk(x = 480, moon = paper) {
    hatch(slate, "M0 0H800V400H0Z", night, 6, .09);
    oval(moon, x, 123, 88);
    for (let i = 0; i < 58; i++) {
      const y = roll(206), start = roll(800) - 110;
      stroke(i % 3 ? slate : haze, start, y, start + 30 + roll(270), y - 5, roll(5));
    }
    hatch(haze, "M0 110L89 134L153 114L208 145L258 144L381 196L511 142L594 165L730 113L800 145V325H0Z", slate, 4);
    cut(night, "M0 175L63 146L161 178L257 161L410 230L587 175L617 170L635 173L717 147L800 168V400H0Z");
    for (let i = 0; i < 240; i++) {
      const y = 212 + roll(188), start = roll(830) - 85;
      stroke(i % 7 ? slate : haze, start, y, start + roll(110), y - 1, roll(3));
    }
  }
  function windowFrame() {
    for (const x of [67, 124, 251, 564, 672, 732]) {
      block(ink, x, 0, 18, 305);
      block(haze, x, 0, 2, 304);
    }
    block(ink, 0, 55, 800, 17);
    block(ink, 0, 294, 800, 55);
    wood(309);
  }
  function bench() {
    cut(ink, "M208 173L582 158L589 220L585 248L621 278L623 296L579 296L574 352L560 354L554 296L262 302L250 360L230 361L234 304L191 304L191 279L224 248Z");
    hatch(haze, "M218 183L572 168L576 206L222 219Z M224 225L577 212L577 240L225 250Z M230 257L581 249L610 275L201 281Z", night, 5, .037);
    stroke(paper, 209, 279, 613, 272);
    for (const x of [238, 554]) oval(ink, x, 192, 4);
  }
  function slip(x: number, y: number, a: number, scale = 1, seal = true) {
    at(x, y, a, () => {
      cut(ink, "M3 4L167 0L171 103L8 113Z");
      cut(paper, "M0 0L161 -4L158 93L1 101Z");
      for (let i = 0; i < 5; i++) stroke(haze, 12, 13 + 13 * i, 78 + roll(62), 10 + i * 13, 3);
      if (seal) {
        block(red, 113, 54, 33, 29);
        cut(paper, "M118 77V59H140V77ZM124 71V65H135", 2);
      }
    }, scale);
  }
  function mug(x: number, y: number, body: string, scale = 1) {
    at(x, y, 0, () => {
      oval(ink, 29, 106, 139, 20);
      oval(ink, 70, 50, 45, 43);
      oval(paper, 70, 50, 39, 37);
      oval(ink, 70, 50, 27, 29);
      cut(ink, "M-76 0H76L64 95Q0 132 -64 95Z");
      hatch(body, "M-70 0H70L60 89Q0 122 -59 89Z", night, 8, -.25);
      cut(light, "M-62 7L-38 10L-29 99L-49 89Z");
      oval(ink, 0, 0, 77, 17);
      oval(paper, 0, -2, 69, 11);
      oval(night, 5, -2, 58, 8);
    }, scale);
  }
  function portal(x: number, color: string, w = 184) {
    at(x, 0, 0, () => {
      block(ink, -98, 20, 196, 283);
      block(haze, -97, 24, 5, 272);
      hatch(color, "M-86 34H86V288H-86Z", ink, 6, .18);
      cut(ink, "M-69 50H69V191H-69ZM-69 211H69V275H-69Z", 5);
      oval(ink, 62, 197, 13);
      oval(paper, 60, 195, 7);
      stroke(paper, -83, 37, 80, 37);
    }, w / 184);
  }
  function cassette(x: number, y: number, a = 0) {
    at(x, y, a, () => {
      block(ink, -136, -85, 272, 174);
      block(haze, -128, -80, 255, 157);
      block(night, -124, -75, 248, 147);
      block(paper, -114, -62, 228, 87);
      block(red, -114, -61, 228, 15);
      block(ink, -86, -34, 172, 49);
      for (const u of [-62, 62]) {
        oval(ink, u, -10, 32);
        oval(light, u, -10, 20);
        oval(ink, u, -10, 12);
        for (let i = 0; i < 6; i++) at(u, -10, i * Math.PI / 3, () => block(paper, -2, 7, 5, 7));
      }
      block(slate, -28, -20, 56, 16);
      hatch(slate, "M-104 78L-87 39H84L104 78Z");
      for (const u of [-76, -48, 48, 76]) oval(ink, u, 62, 7);
    });
  }
  function curtain() {
    for (const flip of [false, true]) {
      ctx.save();
      if (flip) { ctx.translate(800, 0); ctx.scale(-1, 1); }
      cut(ink, "M0 0H332Q300 175 178 233L205 400H0Z");
      for (let i = 0; i < 10; i++) {
        const x = 18 + 30 * i;
        cut(i === 9 ? red : rust, `M${x} 0 Q${x * .93} 151 ${x * .55} 229 L${x * .63} 400 H${x * .58}L${x * .52} 232Z`);
      }
      ctx.restore();
    }
  }

  ctx.save();
  ctx.lineJoin = "bevel";
  switch (id) {
    case "seven_minutes":
    case "only_two_registered": {
      const rows = id === "seven_minutes" ? 5 : 1;
      hatch(night, "M0 0H800V400H0Z");
      for (let row = 0; row < rows; row++) {
        const y = rows === 1 ? 83 : row * 90 - 10;
        const h = rows === 1 ? 169 : 70;
        for (let i = -2; i <= 2; i++) {
          if (rows === 1 && Math.abs(i) > 1) continue;
          const x = 344 + i * 162;
          const lit = row === rows - 1 && i === 0;
          const w = rows === 1 && i === 1 ? 72 : 116;
          block(ink, x - 7, y - 7, w + 14, h + 16);
          block(lit ? light : rows === 1 ? haze : slate, x, y, w, h);
          block(ink, x + w * .6, y, 8, h);
          block(ink, x, y + h * .29, w, 7);
          block(haze, x - 8, y + h, w + 16, 3);
        }
      }
      cut(ink, "M0 67Q310 224 800 59M0 28Q490 167 800 23", 6);
      rain();
      break;
    }
    case "eleven_years":
      room(false);
      cut(paper, "M307 18H497V291H305Z");
      cut(haze, "M315 289H484L737 400H214Z");
      cut(ink, "M297 15L444 57V332L298 293Z");
      hatch(night, "M308 24L430 61V308L308 285Z");
      oval(light, 405, 191, 11);
      cut(ink, "M453 291L458 245L461 171L481 184L478 247L473 281L481 290Z");
      break;
    case "two_of_everything":
      room();
      cut(ink, "M239 254L318 172H505L562 258L526 356H279Z");
      cut(paper, "M235 257L285 176L217 111L170 199Z M566 257L514 174L596 107L638 200Z");
      for (let i=0; i<4; i++) {
        at(400, 239 - 25 * i, -.035, () => {
          hatch(i === 3 ? paper : haze, "M-93 57L-92 11L-40 -15L40 -15L90 7L95 54Z", night, 6, .12);
          oval(ink, 0, -9, 28, 12);
          block(red, 29, -3, 19, 36);
        });
      }
      hatch(haze, "M237 252H565L531 358H268Z");
      stroke(paper, 242, 252, 559, 252, 6);
      break;
    case "wait_till_it_fits":
      room(false);
      block(haze, 0, 40, 800, 6);
      cut(paper, "M389 44Q391 19 408 36Q427 45 403 58V80L310 124H494L403 80", 6);
      cut(ink, "M365 76H439L509 117L556 323L505 338L480 250L503 393H297L320 250L285 338L237 319L292 113Z");
      hatch(slate, "M366 80L300 119L246 315L278 324L337 159L306 380H491L466 165L518 325L546 317L501 123L433 80L401 158Z");
      cut(paper, "M367 82L333 116L364 120L347 143L405 199L450 139L436 121L462 111L436 79L401 154Z");
      block(ink, 399, 190, 5, 188);
      for (const y of [203, 243, 283]) oval(ink, 415, y, 7);
      break;
    case "three_bags":
      room();
      cut(ink, "M287 193H508L486 367H313Z");
      for (const x of [289, 305, 320]) {
        at(x, 188, (x - 305) * .012, () =>
          hatch(slate, "M0 54L-22 6L-30 -14L28 -54L23 -99L63 -60L103 -84L127 -54L158 -74L179 -27L217 4L196 46Z", ink, 5));
      }
      hatch(haze, "M284 200H511L494 336L469 350H310Z", night, 9, -.12);
      block(ink, 276, 193, 245, 27);
      stroke(light, 286, 193, 509, 193, 5);
      break;
    case "the_cup":
      dusk(327);
      windowFrame();
      oval(paper, 401, 330, 107, 23);
      oval(ink, 401, 330, 101, 19);
      hatch(slate, "M302 115H502L475 329Q400 351 327 329Z", night, 6, -.14);
      cut(light, "M313 118L331 126L352 323L335 324Z M458 314L489 121L481 300Z");
      oval(ink, 402, 115, 101, 20);
      oval(paper, 402, 113, 100, 18);
      oval(night, 403, 115, 94, 14);
      break;
    case "jade_rubbing":
      room(false);
      cut(red, "M365 -22Q428 25 387 92M440 -28Q392 28 404 86", 8);
      oval(ink, 404, 201, 147);
      oval(paper, 400, 196, 143);
      oval(ink, 400, 196, 133);
      oval(haze, 400, 196, 122);
      for (const angle of [0, Math.PI]) {
        at(400, 196, angle, () => {
          cut(ink, "M-5 -12C-66 -67 31 -133 76 -67Q92 13 1 67L28 106L-20 93L-69 103L-41 56Q-4 51 -5 -12");
          cut(paper, "M-2 -21C-42 -66 37 -110 68 -64Q64 3 -4 58Q12 30 -2 -21");
          cut(haze, "M-9 -34Q15 -27 48 -58L34 -24L63 -48Q49 -6 8 19L29 -15L1 0Z");
          oval(ink, 35, -64, 10);
          oval(red, 34, -65, 5);
          cut(paper, "M-14 64L-55 96L-22 81L12 98Z");
        });
      }
      cut(ink, "M331 344L355 287L362 290L372 269L381 303L388 347Z");
      break;
    case "well_of_noon":
      dusk(514);
      cut(ink, "M201 316L316 174L489 176L608 328L543 386L228 372Z");
      hatch(haze, "M239 207H560L542 323Q399 381 256 323Z", night, 4, -.15);
      for (const y of [221, 263, 297]) cut(night, `M246 ${y}Q399 ${y+68} 552 ${y}`, 7);
      for (let i=0; i<3; i++) for (let x=282; x<535; x+=100) {
        const u = x + i % 2 * 42, y=240+i*34-((u-399)**2/600);
        stroke(night, u, y, u + 5, y + 39, 6);
      }
      oval(ink, 400, 188, 175, 68);
      oval(paper, 400, 183, 170, 63);
      oval(ink, 400, 186, 139, 48);
      cut(haze, "M281 189Q363 114 525 180Q367 146 281 189");
      cut(ink, "M225 174L224 76L208 51H586V79H249V187Z");
      stroke(ink, 396, 59, 401, 210, 8);
      stroke(haze, 404, 59, 405, 214);
      break;
    case "paper_ferry":
      dusk(361);
      wood(274);
      oval(ink, 448, 330, 171, 15);
      cut(paper, "M279 309L311 239L295 201L237 240L291 144L322 206L440 206L472 119L484 67L503 100L550 170L529 181L488 153L481 239L491 323L447 270L429 241L355 256L318 315L325 245Z");
      hatch(haze, "M315 233L294 159L324 212H439L482 110L464 230L445 254L353 253L332 236L320 304Z", night);
      cut(night, "M324 224L426 231L350 248Z M481 120L498 143L535 163L529 168Z");
      cut(red, "M430 188L478 194L426 203L308 164L399 182L385 172Z");
      break;
    case "silent_meter":
      room();
      at(400, 232, .35, () => {
        cut(ink, "M-54 -114L-51 -91C-105 -74 -34 -23 -82 -11Q-59 12 -88 52C-122 145 101 149 86 54Q60 10 82 -11C35 -23 102 -85 50 -90L48 -114Z");
        hatch(red, "M-42 -103Q-85 -72 -44 -44L-62 -4Q-38 14 -74 60C-90 128 100 128 72 56Q40 13 61 -6L44 -44Q85 -72 42 -103Z", ink, 5);
        block(ink, -12, -174, 25, 191);
        for (let i=0;i<4;i++) stroke(light, i*4-6, -165, i*7-10, 69, 1.2);
        cut(ink, "M-27 58H27L10 115H-11Z");
        cut(paper, "M-27 -26Q-42 -37 -39 -10Q-24 17 -42 19 M35 -28Q44 -16 35 -4T39 21", 4);
        block(paper, -26, 29, 52, 6);
      });
      stroke(paper, 295, 73, 537, 341, 4);
      stroke(ink, 291, 72, 523, 345, 7);
      break;
    case "two_parcels":
      room();
      for(const dx of [-1,1]) {
        at(401 + dx*34, 215, dx*.18, () => {
          ctx.scale(dx, 1);
          cut(paper, "M0 -122H171V107H0L14 76L4 48L15 18L7 -13L13 -37L4 -56L11 -79Z");
          hatch(haze, "M14 -106H157V76H14L29 27L19 -29L25 -58Z", slate, 4);
          oval(ink, 106, -40, 30, 43);
          cut(ink, "M57 76L66 6L106 -14L149 11V76Z");
          oval(night, 49, 9, 20, 26);
          cut(night, "M19 76V43L52 19L81 45V77Z");
          for (let j=0;j<4;j++) block(paper, 29, 43+j*9, 44, 3);
        });
      }
      break;
    case "floor_eight":
      room(false);
      block(ink, 218, 8, 364, 298);
      block(paper, 248, 37, 300, 251);
      hatch(haze, "M249 39H371L329 281H249Z M427 39H549V281H469Z", night);
      block(ink, 295, 39, 5, 245);
      block(ink, 507, 39, 5, 245);
      cut(haze, "M331 289H473L557 400H168Z");
      cut(ink, "M253 278L326 283L419 47L480 284L549 280H249Z");
      block(red, 582, 157, 19, 69);
      oval(light, 591, 208, 6);
      break;
    case "return_ticket":
    case "sixty_seconds_of_platform_three":
      dusk(id === "return_ticket" ? 285 : 521, id === "return_ticket" ? paper : red);
      cut(ink, "M0 0H800L704 39L77 97H0Z M0 242L800 216V400H0Z");
      hatch(slate, "M0 276L800 226V400H0Z", night, 8, .06);
      for(const x of [110, 636]) {
        block(ink, x, 0, 31, 300);
        stroke(ink, x+12, 130, x-97, 8, 16);
        stroke(haze, x+25, 68, x+25, 290, 3);
      }
      bench();
      if (id === "return_ticket") {
        slip(232, 235, -.34, 1.07, false);
        slip(398, 174, .14, 1.16);
      } else {
        cut(red, "M314 260L345 221L373 216L403 183Q419 176 416 192L401 208L487 171Q515 167 489 188L435 216L518 199Q546 207 515 219L436 236L511 231Q532 242 507 249L431 255L475 260Q492 273 468 277L367 282Z");
        stroke(paper, 342, 231, 365, 275, 5);
      }
      break;
    case "voicemail":
    case "ten_minutes_off_record":
      room(false);
      if (id === "voicemail") {
        portal(400, slate);
        block(ink, 530, 134, 62, 87);
        oval(haze, 561, 175, 18);
        oval(red, 561, 175, 10);
      } else {
        cut(ink, "M561 0L492 110L539 98L423 210L460 221L350 307", 10);
        cut(haze, "M561 0L502 108L542 94L430 209L470 226L332 292M488 150L600 155L694 220", 2);
      }
      at(394, 220, -.29, () => {
        ctx.fillStyle = ink;
        ctx.beginPath();
        ctx.roundRect(-82,-145,164,290,19);
        ctx.fill();
        block(paper, -72, -110, 144, 219);
        block(slate, -67, -105, 134, 209);
        oval(haze, 0, 127, 10);
        for (let x=-59; x<=59; x+=5) {
          const h = Math.sin(Math.PI * (x+60)/120) * roll(48);
          block(x<12 ? light : red, x, -h, 3, h*2 + 3);
        }
        stroke(haze, -19, -126, 19, -126, 4);
      });
      break;
    case "spare_key":
      dusk(351);
      windowFrame();
      mug(458, 209, paper);
      at(314, 257, .36, () => {
        oval(ink, 0, 0, 51);
        oval(paper, 0, 0, 45);
        oval(ink, 0, 0, 29);
        cut(paper, "M34 -8H184V28H170V13H161V37H147V24H133V12H35Z");
        stroke(slate, 56, 2, 174, 2, 4);
      });
      break;
    case "locked_greenhouse":
      dusk(459, red);
      cut(ink, "M93 289V123L407 24L726 133V312H94Z");
      hatch(haze, "M110 137L407 41L709 141V274H110Z", night, 5, .35);
      for (let x=151; x<=699; x+=85) stroke(ink, x, 282, x, 42 + Math.abs(x-407)*.318, 13);
      block(ink, 99, 137, 612, 15);
      block(ink, 99, 213, 612, 13);
      cut(paper, "M65 125L397 13L744 127L714 126L692 136L647 114L621 120L587 103L406 39L171 124L139 119L92 140Z");
      cut(ink, "M253 5L301 -17L513 339L484 352Z");
      rain(true);
      break;
    case "paper_umbrella":
      room(false);
      block(ink, 0, 88, 800, 16);
      for (let i=0;i<4;i++) {
        at(231+107*i, 96, .08, () => {
          cut(paper, "M-42 3C-43 -52 0 -50 0 -19V231", 9);
          hatch(i === 3 ? red : haze, "M-39 17L-4 41L16 21L35 39L0 214Z", ink, 6);
          cut(ink, "M-22 44L0 213L19 43L0 124Z");
          block(paper, -24, 80, 48, 8);
        });
      }
      oval(haze, 506, 336, 94, 11);
      oval(night, 509, 336, 68, 8);
      oval(haze, 492, 337, 33, 4);
      rain();
      break;
    case "breakfast_postcard":
      room();
      slip(253, 224, .19, 1.43, false);
      oval(ink, 401, 298, 164, 21);
      cut(paper, "M258 190L296 249L368 293H446L500 261L547 190Z");
      hatch(haze, "M353 202L384 289H443L502 253L537 191Z", slate, 4);
      oval(ink, 402, 185, 147, 36);
      oval(light, 402, 182, 135, 26);
      for(const x of [328,388,451]) cut(haze, `M${x} 141q16 -18 0 -36t5 -49`, 4);
      stroke(ink, 428, 192, 582, 80, 14);
      break;
    case "last_stretcher":
      dusk(313, rust);
      hatch(slate, "M0 383L334 199L516 181L800 356V400H0Z");
      cut(ink, "M114 349L503 164L648 195L328 399Z");
      hatch(paper, "M192 289L477 145L601 181L362 355Z", haze, 4, .15);
      cut(slate, "M219 291L478 159L577 178L328 333Z");
      for(const x of [317,392]) stroke(ink,x,220-(x-317)*.5,x+157,276-(x-317)*.67,15);
      stroke(light, 125, 323, 515, 125, 11);
      stroke(light, 296, 395, 640, 154, 11);
      for (let i=0; i<7; i++) stroke(haze, 343+6*i, 348-4*i, 365+6*i, 369-4*i, 4);
      break;
    case "copies_of_twilight":
      room(false);
      curtain();
      at(400, 197, -.15, () => {
        block(light, -143, -132, 286, 260);
        hatch(slate, "M-127 -116H127V94H-127Z");
        cut(paper, "M-83 94Q-49 60 -52 10L-49 -49L-83 -82L-36 -72L-46 -103L-13 -84L23 -109L16 -74L58 -38L97 34L79 59L57 60L4 11L23 94Z");
        cut(ink, "M-62 93L-86 64L-69 62L-100 10L-71 18L-106 -33L-79 -30L-94 -60L-47 -49L-29 -24L-35 49Z");
        cut(red, "M-53 -27L42 -48L47 -37L-52 -17ZM71 1L36 37L49 47L81 16Z");
        oval(ink, 19, -23, 6);
        oval(ink, 77, 37, 6);
      });
      break;
    case "quiet_room_eighteen":
      room(false);
      block(ink, 177, 0, 469, 299);
      hatch(haze, "M198 0H625V268H198Z", slate, 6, .32);
      cut(ink, "M266 268L293 218L367 186C324 42 472 5 441 181L503 214L531 268Z");
      cut(ink, "M336 193C306 164 305 106 328 86L302 65L278 94Q269 179 303 201Z");
      cut(night, "M299 190Q215 304 87 336T0 329", 6);
      slip(322, 163, -.03, 1.26, false);
      stroke(light, 530, 0, 416, 165);
      break;
    case "tomorrow_receipt":
      room();
      slip(279, 145, -.18, 1.5);
      cut(ink, "M182 275Q225 211 299 242C343 246 390 278 486 216L513 193Q562 231 558 308Q376 360 190 323Z");
      cut(paper, "M197 277Q236 230 313 256Q420 305 516 211L542 263Q338 341 190 302Z");
      cut(red, "M346 269C250 91 488 160 375 259C529 69 519 215 373 271L342 333M371 272L458 333", 8);
      oval(paper, 396, 288, 25);
      cut(ink,"M388 278L401 305", 4);
      break;
    case "borrowed_twilight":
      dusk(398);
      cut(ink, "M116 400L193 318L236 312L252 38L557 33L570 309L634 356L672 400Z");
      hatch(slate, "M207 335L246 86H324V335Z M477 327L483 66L544 74L567 331Z");
      // The last sliver of light passes between the two stone pillars.
      cut(paper, "M338 97L457 97L471 262L329 254Z");
      oval(red, 395, 198, 55);
      cut(night, "M305 280V192L361 208L381 239L489 164V283Z");
      hatch(haze, "M245 45H553V86H240Z M248 323H535L604 397H173Z");
      cut(ink, "M251 346H552M221 371H585", 11);
      break;
    case "funeral_witness":
    case "empty_signoff":
      room(id === "empty_signoff");
      if (id === "funeral_witness") {
        portal(401, rust);
        for (const x of [242, 554]) {
          block(paper, x, 159, 15, 149);
          cut(light, `M${x+7} 157q-17 -10 3 -49q16 43 -3 49`);
          oval(haze, x+8, 308, 28, 4);
        }
      }
      cut(ink, "M301 111H483L496 242L513 268V369H489L484 291H327L321 368H300V276L316 236Z");
      hatch(haze, "M319 130H468L474 227H333Z M319 245H482L495 275H312Z", night, 6, .21);
      for(let x=348;x<463;x+=37) block(ink,x,125,27,98);
      stroke(paper, 300, 114, 478, 114, 4);
      if (id === "empty_signoff") slip(382, 229, .19, .71);
      else for(let i=0;i<4;i++) stroke(paper, 296, 340+i*6, 325, 336+i*6, 4);
      break;
    case "three_dry_alarms":
      room(false);
      oval(ink, 321, 151, 130);
      oval(haze, 321, 151, 121);
      oval(ink, 321, 151, 118);
      oval(paper, 321, 151, 105);
      for (let i=0;i<60;i++) {
        at(321,151,i * Math.PI / 30, () => stroke(ink, 0, -100, 0, i%5 ? -94 : -81, i%5 ? 1 : 5));
      }
      stroke(ink, 321, 151, 345, 205, 12);
      stroke(ink, 321, 151, 404, 124, 5);
      oval(red, 321, 151, 11);
      slip(389, 168, .17, 1.35);
      slip(327, 239, -.04, 1.33);
      for(let i=0; i<65; i++) oval("#34485266", 337+roll(188), 311+roll(34), roll(17), roll(8));
      rain();
      break;
    case "nightshift_slot_seventeen":
      room(false);
      hatch(slate, "M177 44L624 54L656 371L137 365Z");
      block(ink, 203, 67, 393, 228);
      cassette(400, 180);
      for (let i=0;i<6;i++) {
        block(ink, 214+i*62, 305, 57, 42);
        block(i === 0 ? red : paper, 215+i*62, 300, 54, 31);
      }
      cut(ink, "M595 218Q707 119 714 270Q698 370 800 320", 14);
      break;
    case "umbrella_for_one_more":
      dusk(328);
      bench();
      at(481, 185, .19, () => {
        cut(ink, "M0 -144V117Q-25 148 -41 110", 10);
        cut(paper, "M-2 -144V113", 3);
        cut(ink, "M-209 11Q-184 -108 0 -122Q182 -104 212 11Q167 -9 139 24Q89 0 19 36Q-36 0 -125 29Q-178 -4 -209 11Z");
        cut(red, "M-200 2Q-175 -100 0 -117Q170 -98 201 2Q162 -9 139 18Q87 -6 19 29Q-37 -5 -125 22Q-177 -9 -200 2Z");
        hatch(rust, "M-199 3Q-132 -97 -1 -117Q-91 -82 -126 22Q-165 -6 -199 3Z M19 29Q11 -89 0 -117Q123 -69 139 18Q76 -8 19 29Z");
        cut(paper, "M-198 0Q-174 -95 0 -118Q171 -101 201 2M-126 22Q-106 -66 0 -118Q18 -33 19 28M0 -118Q111 -75 139 17", 2);
      });
      break;
    case "red_pulse_at_the_door":
      room(false);
      portal(400, slate);
      cut(red, "M313 286H487L739 395L603 355L630 386L199 342L342 322L141 305Z");
      stroke(light, 324, 288, 472, 288, 6);
      cut(ink, "M0 282Q111 210 249 266L355 251L248 279Q398 269 474 235L574 272Q716 203 800 239V0H0Z");
      for(let i=0;i<80;i++) {
        const x = roll(800), y = 176+roll(80);
        stroke(night, x, y+roll(38), x+roll(140), y, roll(8));
      }
      break;
    case "two_names_at_workbench":
      room();
      oval(ink, 434, 326, 227, 41);
      cut(red, "M0 249C314 388 26 97 253 152S624 380 721 250S491 178 483 106Q494 48 553 72T701 5", 6);
      at(478, 98, .57, () => {
        cut(light, "M-14 0Q0 -29 13 0L0 326Z");
        oval(ink, 0, 14, 6, 16);
        stroke(red, -20, 33, 1, 16, 5);
      });
      hatch(red, "M232 189H325L334 312H219Z", ink, 5, -.06);
      for (const y of [188,314]) oval(haze, 276, y, 66, 13);
      oval(ink, 276, 187, 23, 5);
      break;
    case "one_more_under_the_lamp":
      room();
      cut(ink, "M395 284L403 222Q398 188 346 147Q357 127 393 157L388 93Q395 66 407 94L419 145L450 75Q473 54 468 94L454 163Q475 189 444 220L460 294Z");
      mug(400, 234, haze, 1.18);
      break;
    case "the_weightless_badge":
      room(false);
      for(let x=0; x<800; x+=129) {
        const lit = x === 387;
        for(let y=31; y<271; y+=137) {
          at(x, y+18, lit ? -.11 : .04, () => {
            oval(ink, 0, 0, 11);
            block(lit ? light : slate, -51, 17, 102, 116);
            block(ink, -23, 13, 46, 18);
            stroke(lit ? red : haze, -9, 1, -14, 21, 5);
            stroke(lit ? red : haze, 5, -3, 12, 20, 5);
            oval(night, 0, 67, 24, 29);
            cut(night, "M-39 120Q-35 81 -3 88Q30 80 39 121Z");
          });
        }
      }
      break;
    case "the_last_red_door":
      room(false);
      portal(286, red);
      portal(518, red);
      for (const x of [286,518]) {
        block(ink, x-38, 70, 80, 38);
        block(paper, x-33, 72, 67, 30);
      }
      cut(ink, "M70 56L92 14L453 284L399 304Z");
      hatch(slate, "M103 72L120 46L419 273L395 293Z");
      for(let i=0;i<157;i++) {
        const x=139+roll(416), y=291+roll(103);
        stroke(i%3 ? rust : haze, x, y, x+roll(90), y-2, 1+roll(4));
      }
      break;
    case "the_unclaimed_applause":
      room();
      curtain();
      for(let i=0;i<27;i++) {
        const x = 286 + roll(227), y=99 + roll(91);
        stroke(haze, x, y, 397+roll(22), 358, 3);
        at(x, y, roll(2), () => {
          oval(ink,0,0,29);
          cut(i%4 ? paper : red, "M-26 0L-20 -22L-13 -15L-3 -27L16 -16L15 -9L26 -5L16 9L19 16L-1 23L-18 14L-13 7Z");
          cut(ink, "M13 -7Q3 -18 -9 -6T8 10Q16 2 2 -3Q-9 3 0 6", 3);
        });
      }
      cut(red, "M334 265Q408 239 473 277L434 291L325 375L375 284L344 292Z");
      break;
    case "winter_at_the_other_end":
      dusk(410);
      cut(ink, "M0 0H800V400L529 318V166C529 -2 269 -2 269 166V318L0 400Z");
      cut(slate, "M182 344V175C182 -48 623 -48 623 175V345", 23);
      cut(haze, "M241 312V171C241 -15 557 -15 557 171V313", 4);
      hatch(haze, "M76 400L357 201H442L727 400Z");
      for(let i=0;i<11;i++) {
        const h=13 + i*i * 1.7;
        stroke(ink, 348-h, 199+h, 450+h, 199+h, 2+i);
      }
      cut(light, "M368 200L185 400M432 200L615 400", 7);
      rain(true);
      break;
    case "the_seventh_breakfast":
      dusk(489, rust);
      windowFrame();
      for(let i=0;i<3;i++) {
        const x = 293+113*i;
        oval(ink,x+38,316,107,20);
        at(x, 236, (i-1)*.23, () => {
          cut(ink, "M0 -86C-60 -83 -102 81 0 85C94 86 68 -85 0 -86Z");
          cut(light, "M0 -77C-55 -75 -92 72 0 80C86 82 62 -73 0 -77Z");
          hatch(haze, "M25 -60C56 48 -4 74 -42 54C-20 110 102 58 25 -60Z", slate, 4);
        });
      }
      break;
    case "blank_track_five":
      room(false);
      block(ink, 163, 0, 495, 237);
      hatch(haze, "M185 0H637V219H185Z", slate);
      for(let i=0;i<5;i++) {
        const x=324 + i * 35, y=127 - Math.sin(i*.8) * 78;
        cut(ink, `M${x} ${y}Q${x+6} 129 ${x-15} 189`, 17);
      }
      cut(night, "M156 241L629 238L799 400H0Z");
      for(let i=-4;i<5;i++) {
        const x=392+i*46;
        stroke(ink,x,251,x+i*31,412,10);
        const y= 286+roll(94);
        block(i===0 ? red : paper,x-17+i*(y-251)*.19,y,39,17);
      }
      break;
    case "the_towel_on_the_gate":
      room(false);
      portal(402, slate);
      block(ink, 198, 75, 408, 21);
      cut(ink, "M311 91Q316 59 337 70H522Q469 175 534 291L298 319Q332 188 311 91");
      hatch("#526f85", "M330 87Q318 72 338 75H506Q438 187 522 281L313 305Q351 193 330 87", night);
      cut(haze, "M355 84L359 258L381 90L397 122L422 81L405 271L459 75L374 80Z");
      cut(light, "M319 284L500 261M319 293L509 269", 4);
      for(let i=0; i<45; i++) {
        const x=roll(800), y=295+roll(100);
        stroke(i%2 ? slate : haze, x, y, x+roll(100), y, roll(5));
      }
      break;
    case "the_unmatched_luggage_claim":
      room();
      cut(ink, "M337 168V110Q409 90 473 109V175", 19);
      stroke(paper, 337, 108, 473, 108, 5);
      block(ink, 218, 135, 358, 213);
      hatch(slate, "M227 144H568V331H228Z");
      block(ink, 218, 184, 354, 14);
      for (const x of [262, 525]) {
        block(ink, x, 136, 24, 196);
        block(paper, x-4, 172, 32, 34);
      }
      cut(light, "M308 138L316 334M317 138L324 338M491 134L480 333M224 250L571 212", 5);
      slip(374, 178, .33, .8);
      break;
    case "from_the_eighth_bar":
      room();
      block(ink, 143, 238, 513, 141);
      for(let i=0;i<18;i++) block(paper,153+i*27,267,25,89);
      for(let i=0;i<17;i++) if (![2,6].includes(i%7)) block(ink, 170+i*27,261,17,57);
      cut(paper, "M220 77Q360 42 402 87Q553 51 570 83V246L397 256L229 245Z");
      stroke(ink, 402, 87, 397, 256, 4);
      for (const x of [242,412]) for(let j=0;j<3;j++) {
        const y=107+j*46;
        for(let i=0;i<5;i++) stroke(ink,x,y+i*6,x+128,y-5+i*6,1.5);
        for(let i=0;i<5;i++) {
          const u=x+i*24+11, v=y+5+roll(15);
          oval(ink,u,v,5,4);
          stroke(ink,u+4,v,u+4,v-16);
        }
      }
      break;
    case "before_the_credits_end":
      room(false);
      block(paper, 198, 15, 402, 212);
      curtain();
      cut(haze, "M363 259L205 400H574L441 249Z");
      for(let j=0; j<3; j++) {
        for(let x=109+j*25; x<800; x+=145) {
          at(x, 219+73*j, 0, () => {
            cut(ink, "M-65 124V10Q-53 -34 65 -5V120Z");
            hatch(rust, "M-58 106V14Q-43 -28 54 1V120Z");
            stroke(red,-56,12,48,3,6);
          });
        }
      }
      break;
    case "when_the_siren_stops":
      room(false);
      block(haze, 184, 35, 440, 206);
      hatch(night, "M197 46H611V230H197Z", slate);
      block(ink,173,237,459,16);
      cut("#decda74c", "M0 350L391 81L435 198L0 390Z");
      oval(light,407,139,97,71);
      oval(ink,410,136,12,10);
      for (const x of [212,386,560]) {
        block(ink,x-65,258,130,138);
        block(slate,x-56,266,111,35);
        block(haze,x-53,262,106,4);
      }
      break;
    case "second_slice_of_cake":
      room(false);
      block(ink, 208, 24, 380, 283);
      block(haze, 208, 311, 379, 14);
      block(slate, 231, 36, 336, 73);
      for(let j=0;j<7;j++) stroke(ink, 225, 45+j*10, 578, 44+j*10, 3);
      oval(paper,400,283,150,22);
      cut(rust, "M283 204L509 173L492 261L310 282Z");
      cut(paper, "M283 210L282 190L405 150L511 173L508 191L332 219L301 231Z M298 245L501 209V225L302 264Z");
      stroke(light,390,184,382,75,5);
      cut(red, "M384 77L470 82L442 101L473 122L385 116Z");
      break;
    case "third_window":
      room(false);
      block(ink, 234, 0, 334, 311);
      hatch(haze, "M250 0H550V247H250Z", slate);
      for(let i=0;i<3;i++) {
        const x=303+i*98;
        block(ink,x-28, 45, 55, 77);
        block(i === 2 ? red : night,x-24, 50, 47, 65);
        oval(paper,x,60,6);
        stroke(ink,x,0,x,60,4);
      }
      block(haze,238,234,328,7);
      at(400,289,-.09,()=>cassette(0,0),.8);
      break;
    case "low_tide":
      dusk(319, red);
      cut(ink, "M0 232L138 175L255 226L340 165L491 263L555 236L687 277L799 264V400H0Z");
      for (const x of [301,467]) {
        cut(ink,`M${x-33} 149Q${x} 44 ${x+37} 149`,6);
        block(ink, x-40, 116, 80, 160);
        block(slate, x-30, 164, 60, 83);
        block(paper,x-40,157,80,5);
        stroke(haze,x-20,173,x-20,238,5);
        stroke(ink,x-31,165,x+30,246,6);
        stroke(ink,x+30,165,x-31,246,6);
      }
      for(let i=0;i<130;i++) {
        const x=roll(800),y=282+roll(118);
        stroke(i%9 ? slate : haze,x,y,x+roll(110),y-2,roll(3));
      }
      break;
    default:
      ctx.restore();
      return false;
  }
  ctx.restore();
  return true;
}
