// The Bloom look: a soft object filled with wide bands of strong colour.
// Measured on 2026-10-26 from two frames of "Eternal Bloom" (teknosis_sis,
// made in Cinema 4D). Every pixel of those frames is one saturated colour
// times a soft light, plus a pale lavender on the parts that face up, in
// linear light: colour = band * lamp + lavender * sky. Over 140,000 pixels
// that rule misses by about a third of the smallest step an eye can see.
// So:
//  1. The colour belongs to the object. It runs along each part in wide
//     bands, and the bands move. Light never picks the colour.
//  2. Light only makes a colour brighter or dimmer (lamp 0.3 to 0.95). A
//     shadow is the same colour, a little darker: no navy shadow, no rim,
//     no shine. Tops that face up go paler, toward lavender.
//  3. Neighbouring bands meet through cream or navy, so no two colours
//     mix to mud.
//  4. The edge is sharp, and the ground is one flat pale lavender.
float map(vec3 p);
float bss(float a,float b,float x){float k=clamp((x-a)/(b-a),0.,1.);return k*k*(3.-2.*k);}
// The six band colours in linear light, as the reel shows them at full lamp.
const vec3 BLOOM_BLUE=vec3(.053,.165,1.);    // #4171ff
const vec3 BLOOM_CREAM=vec3(1.,.888,.578);   // #fff2c8
const vec3 BLOOM_GREEN=vec3(.247,.48,.002);  // #88b808
const vec3 BLOOM_PINK=vec3(1.,.6,.74);       // #ffcbdf
const vec3 BLOOM_RED=vec3(.8,.034,.082);     // #e73451
const vec3 BLOOM_NAVY=vec3(.001,.013,.08);   // #041f50
const vec3 BLOOM_LAV=vec3(.776,.738,1.);     // #e4dfff, the light from above
const vec3 BLOOM_BG=vec3(.863,.886,.941);    // #dce2f0, already as the screen shows it
// The colour run. x is a place along a part; the run repeats every 1.
vec3 bloomBand(float x){x=fract(x);
if(x<.155)return mix(BLOOM_BLUE,BLOOM_CREAM,bss(.09,.155,x));
if(x<.25)return mix(BLOOM_CREAM,BLOOM_GREEN,bss(.2,.25,x));
if(x<.41)return mix(BLOOM_GREEN,BLOOM_PINK,bss(.34,.41,x));
if(x<.58)return mix(BLOOM_PINK,BLOOM_RED,bss(.46,.58,x));
if(x<.79)return mix(BLOOM_RED,BLOOM_NAVY,bss(.75,.79,x));
return mix(BLOOM_NAVY,BLOOM_BLUE,bss(.79,.85,x));}
// Light a band colour at point p with normal n. One big soft lamp in
// front, up and to the right, wraps all the way round; a crease gets a
// little less; a top that faces the sky gets the lavender laid on.
vec3 bloomLight(vec3 band,vec3 p,vec3 n){
float k=dot(n,normalize(vec3(.35,.55,.75)))*.5+.5;
float ao=clamp(map(p+n*.1)/.1,0.,1.);
float lamp=(.3+.65*pow(k,1.5))*(.75+.25*ao);
float sky=.42*bss(.25,.95,n.y)*ao;
return band*lamp+BLOOM_LAV*sky;}
// Linear light to the screen.
vec3 bloomScreen(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}
