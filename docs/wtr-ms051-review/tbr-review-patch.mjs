// Review-only. Pure transformations; no file writes, migrations or deploy.
// Pins the exact source generator, its previous static test and staged DEV.
import {createHash} from 'node:crypto';
export const pins=Object.freeze({
 staged:"af4540ef2c8edad3e52eaff23e07558c8abdbd1933d124b96c5c6645a39de161",
 generator:"057f38ef073c88e3528814ca23bcaab13c1d4e7bd60662d46e0dd24dc7cf8203",
 staticTest:"b3dd47c44a80a1ce8177dd139f72b4fc689c5829699e13abe7de33ebffa7c6ce",
 policy:"21bade799c1c382e0dea61febcd5f5033b314da385cd4dac3c63aa1876e4da95"
});
export const digest=s=>createHash('sha256').update(s).digest('hex');
export function replacePinned(kind,source){
 if(!['staged','generator','staticTest'].includes(kind)||digest(source)!==pins[kind])throw Error('PIN_MISMATCH');
 const before=kind==='staticTest'?'old\\?\\.schedule_tbr_arrival_at':'old?.schedule_tbr_arrival_at';
 const after=kind==='staticTest'?'old\\?\\.scheduleTbrArrivalAt':'old?.scheduleTbrArrivalAt';
 if(source.split(before).length!==2)throw Error('ANCHOR_COUNT');
 return source.replace(before,after);
}
