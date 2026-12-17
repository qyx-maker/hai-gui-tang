import type {Pose} from '../lib/ward/types'
export type {Pose}
export const roles={
  doctor:['值班医生','北楼阅片窗','校准监护纸，找出仍有心跳的床位。'],
  nurse:['夜班护士','南楼值班电话','接通床号，接回失联的队员。'],
  family:['死者家属','西侧探视门','唤起兄弟之间的叩门暗号。'],
  orderly:['护工','东侧转运雨棚','解除转运床脚刹，改变转运路线。'],
}
export type Role=keyof typeof roles
export type Member={id:number;name:string;role:Role|'';pose:Pose;injury:number}
export type Line={seq:number;name:string;role:Role;kind:'ask'|'talk';text:string;answer:string}
export type Layout={blocks:number[][];stations:Record<string,[number,number,string]>;bounds:number[]}
export type Shift={
  clock:string;objective:string;code:string;me:number;host:number;members:Member[];map:Layout;live:boolean;title:string;intro:string;
  history:Line[];notes:string[];tools:Role[];hurt:boolean;busy:boolean;
  state:{chapter:number;cup:string;tape:string;carrier:Role|'';trapped:Role|'';lamp:string;door:string;serial:number;source:number[];sample:string;deadline:number;warned:boolean;teeth:number;card:boolean;collected:boolean;placed:boolean;dropped:number[];calls:string[];dark:boolean;seen:string;evidence:string;erased:boolean;route:string;guard:string;seam:number[];catches:number;revision:number;stage:number;traced:boolean;released:boolean;beats:string;ending:string}
}
export type Packet=Record<string,unknown>
