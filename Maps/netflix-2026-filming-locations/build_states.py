import json, urllib.request, urllib.parse
D=[("AZ","Arizona","Chambers","Chambers_(TV_series)","#6b5b73"),("CA","California","Virgin River","Virgin_River_(TV_series)","#4f7a4a"),
("CO","Colorado","The Ranch","The_Ranch_(TV_series)","#8a6a3c"),("CT","Connecticut","Gilmore Girls: A Year in the Life","Gilmore_Girls:_A_Year_in_the_Life","#b5651d"),
("DC","District of Columbia","House of Cards","House_of_Cards_(American_TV_series)","#8b1a1a"),("FL","Florida","Griselda","Griselda_(miniseries)","#e0457b"),
("GA","Georgia","Raising Dion","Raising_Dion","#2a6fdb"),("IL","Illinois","Chicago Party Aunt","Chicago_Party_Aunt","#e8a23a"),
("IN","Indiana","Stranger Things","Stranger_Things","#d1202f"),("MA","Massachusetts","Locke & Key","Locke_&_Key_(TV_series)","#2c6e8a"),
("MO","Missouri","Ozark","Ozark_(TV_series)","#1f4e5f"),("NV","Nevada","Obliterated","Obliterated_(TV_series)","#c9a227"),
("NY","New York","Orange Is the New Black","Orange_Is_the_New_Black","#e8731a"),("NC","North Carolina","Outer Banks","Outer_Banks_(TV_series)","#1b8fa8"),
("OH","Ohio","Devil in Ohio","Devil_in_Ohio","#7a1f1f"),("OR","Oregon","Trinkets","Trinkets_(TV_series)","#e5646f"),
("SC","South Carolina","Sweet Magnolias","Sweet_Magnolias","#d9788f"),("TX","Texas","Ransom Canyon","Ransom_Canyon","#b8743a"),
("VT","Vermont","Wednesday","Wednesday_(TV_series)","#2e2a3a"),("WA","Washington","Maid","Maid_(TV_series)","#2f5d6e"),
("WI","Wisconsin","Monster: The Jeffrey Dahmer Story","Monster:_The_Jeffrey_Dahmer_Story","#6b4a2b")]
q=urllib.parse.urlencode({"action":"query","prop":"pageimages","piprop":"thumbnail","pithumbsize":700,"redirects":1,"format":"json","titles":"|".join(d[3].replace("_"," ") for d in D)})
r=urllib.request.Request("https://en.wikipedia.org/w/api.php?"+q,headers={"User-Agent":"mapping-challenge-script"})
j=json.load(urllib.request.urlopen(r))["query"]
norm={n["from"]:n["to"] for n in j.get("normalized",[])};red={n["from"]:n["to"] for n in j.get("redirects",[])}
img={p["title"]:p.get("thumbnail",{}).get("source") for p in j["pages"].values()}
out={}
for a,s,sh,w,c in D:
    t=w.replace("_"," ");t=norm.get(t,t);t=red.get(t,t)
    out[a]={"state":s,"show":sh,"color":c,"img":img.get(t)}
    print(a,sh,"->",t,bool(img.get(t)))
json.dump(out,open("shows.json","w"),indent=1)
