"""Exercise the transcript checker itself using temporary strings, not the file digests."""
from audit import ROOT,VERDICTS,audit
from model import validate,require


def main():
    audit()
    n=0
    for mode,tail in VERDICTS.items():
        data=(ROOT/"logs"/(mode+".log")).read_text("utf8")[:-len(tail)-1]
        cases=[("missing line",data.split("\n",1)[1]),("extra record",data+"TRACE tick=42\n"),
               ("compiler warning",data.replace("warning: Some","warning: Other",1)),
               ("source",data.replace("RTL sha256=","RTL sha256=0",1)),
               ("status",data.replace("EXIT 0","EXIT 1",1))]
        if mode=="matrix":
            for field in ["cancel=16","other=240","writes=2160","retries=720","double_blocked=11856",
                          "cumulative=741","collisions=2304"]:
                cases.append((field,data.replace(field,field+"0",1)))
        else:
            for field in ["ns","arg","slot","pre","add","pending","wb","write","wa","wd","raw","valid",
                          "data","corr","unc","want","wc","wu"]:
                cases.append((field,data.replace(" "+field+"="," "+field+"=1",1)))
            if mode!="normal":
                for field in ["ILLEGAL tick=","expected_wd=","READBACK tick=","EXIT 1"]:
                    cases.append((field,data.replace(field,field+"0",1)))
                cases.append(("no readback","\n".join(data.splitlines()[:-4])+"\n"))
        for label,bad in cases:
            require(bad!=data,"Test failed to mutate "+label)
            try:
                validate(bad,mode)
            except ValueError:
                n+=1
            else:
                raise AssertionError("Accepted altered "+mode+" "+label)
        print("REJECT",mode,len(cases))
    require(n==119,"Wrong count")
    print("PASS scrub transcript checker rejected",n,"alterations")


if __name__=="__main__":
    main()
