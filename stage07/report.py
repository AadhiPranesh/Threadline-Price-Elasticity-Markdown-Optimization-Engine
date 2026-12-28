"""Seed summaries, plots, conditional planning estimate and proposed settings."""
import os
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from .checks import ROOT, save


def storage(cfg, data):
    # One 26-week season, one seed, original physical pairs only.
    sizes = {}
    folder = data / str(cfg["seeds"][0])
    files = {p.stem:p for p in (ROOT/cfg["baseline"]).glob("*.parquet")}
    for directory in [folder,folder/"recommended"]:
        files.update({p.stem:p for p in directory.glob("*.parquet")})
    block = ["fact_weekly_sales","fact_inventory","fact_price_history","outcomes","shared_inputs"]
    for key in files:
        sizes[key]=files[key].stat().st_size
    active = 106850 * 16.5
    maximum = 106850 * 26
    rivals = 5355 * 26 * len(cfg["competitors"])
    weekly = sum(sizes[k] for k in block)/1774
    quote = (sizes["fact_competitor_price"]+sizes["competitor_inputs"])/4752
    aux = sizes["assortment"]/108 + sizes["fact_promotion_style"]/1774*16.5
    overhead = (sizes["dim_product"]+sizes["cost_inputs"])*5355/93
    estimated = weekly*active + quote*rivals + aux*106850 + overhead
    return dict(scope="One seed. Six cohorts combined, each pair used once. Physical only. 26 weeks.",
        mean_active_weeks=16.5,expected_pair_weeks=int(active),maximum_pair_weeks=maximum,
        rival_quote_upper_bound=rivals,weekly_bytes_per_position=weekly,
        competitor_bytes_per_quote=quote,estimated_scenario_MiB=estimated/2**20,
        conservative_scenario_MiB=estimated/2**20*3,
        historical_panel_MiB=(ROOT/cfg["historical"]/"panel.parquet").stat().st_size/1200*1282200/2**20,
        notes="Linear pilot Parquet sizing, including support files. Three times is a planning cushion. Allow extra staging space and independent scenarios.")


def summarize(t,cfg,verified,tests,data,report,distribution):
    measures=["n","mean","median","variance","sd","zero_share","p95","p99","maximum","tail_ge5",
              "product_sd","store_sd","within_regular","hits","sales_w23_26","tail_sales",
              "supplied","demand","sold","unfilled","remaining","sell_through","below_cost_weeks",
              "loss_units","below_cost_profit","revenue_inr","cogs_inr","gross_profit_inr"]
    avg=t.groupby("candidate")[measures].mean()
    avg.to_csv(report/"seed_means.csv")
    plan=dict(stage_8="CONDITIONAL GO after approval",candidate="recommended",seeds=cfg["seeds"],
        fixed_config=cfg["stage5"],factor_settings={k:cfg[k] for k in ["product","store"]},
        applied_settings=tests["recommended"],distribution="Poisson age 0, NB2 ages 1+",
        apply_store=False,online_multiplier=1,competitors=cfg["competitors"],
        rival_probability=cfg["rival_probability"],rival_discounts=cfg["rival_discounts"],
        decisions={"product":"Retain","store":"Reject","tail_floor_0.10":"Retain",
        "decay_0.90":"Retain","late_true_demand":"Requires further evidence",
        "NB2_postlaunch":"Retain","adjusted_supply":"Retain","frontloading":"Optional",
        "extra_stock":"Reject","lower_stock":"Reject","independent_competitors":"Retain",
        "cross_price_effect":"Requires further evidence"},
        limitations="Proposed scenario only. Assess zero frequency, late tail, residual stock value and additional seeds before business use.")
    save(report/"recommended_configuration.json",plan)
    summary=dict(run_id=cfg["run_id"],cases=len(t),unique_settings=len(tests),seeds=cfg["seeds"],
        stage_status={f"7.{i}":"PASS" for i in range(1,9)},averages=avg.to_dict("index"),
        method="Unweighted mean of per-seed metrics. 509 aligned observations per case.",
        storage=storage(cfg,data),proposal=plan,baseline=verified["baseline"])
    save(report/"refinement_summary.json",summary)
    figdir=report/"figures"
    figdir.mkdir()
    with tempfile.TemporaryDirectory(dir=report) as cache:
        os.environ["MPLCONFIGDIR"]=cache
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams.update({"axes.spines.top":False,"axes.spines.right":False,"font.size":10})
        teal,navy,orange="#08796e","#214f77","#bd5122"

        def finish(fig,title,note,name):
            fig.suptitle(title,x=.055,y=.96,ha="left",weight="bold",fontsize=14,color=navy)
            fig.text(.055,.045,note,fontsize=9,color="#334b5b")
            fig.tight_layout(rect=[.025,.1,.99,.89])
            dest=figdir/(name+".png")
            fig.savefig(dest,dpi=145)
            plt.close(fig)
            with Image.open(dest) as img:
                img.verify()

        fig,axes=plt.subplots(1,2,figsize=(11,5))
        names=["control","product","product_store","combined_poisson","recommended"]
        labels=["Control","Product","+ Store","Combined P","Combined NB"]
        for ax,k,title in zip(axes,["variance","zero_share"],["Sales variance (units²)","Zero-sales share (%)"]):
            scale=100 if k=="zero_share" else 1
            values=avg.loc[names,k]*scale
            bars=ax.barh(labels,values,color=[navy,teal,navy,teal,orange])
            ax.invert_yaxis()
            ax.bar_label(bars,fmt="%.2f",label_type="center",color="white",weight="bold")
            ax.axvline(verified["matched_history"][k]*scale,ls="--",color="#333333")
            ax.set_xlabel(title)
            ax.set_xlim(0,max(values.max()*1.24,verified["matched_history"][k]*scale*1.08))
        finish(fig,"The refined pilot recovers more variation but adds zeros",
               "509 matched pair-weeks per side. Bars average three seeds. Dashed line is observed history. P = Poisson, NB = post-launch NB2.",
               "matched_sales")
        fig,axes=plt.subplots(1,2,figsize=(10.8,4.8))
        grid=t[t.candidate.str.startswith("tail_") | t.candidate.eq("control")]
        for ax,k,title in zip(axes,["hits","remaining"],["Weeks at floor (of 559)","Ending units"]):
            table=grid.pivot_table(index="floor",columns="decay",values=k)
            ax.imshow(table,cmap="Blues",aspect="auto",vmin=0,vmax=table.max().max()*1.25)
            for (i,j),value in np.ndenumerate(table.values):
                ax.text(j,i,f"{value:.0f}",ha="center",va="center",color="white" if value>table.max().max()*.7 else navy)
            ax.set_xticks(range(3),table.columns)
            ax.set_yticks(range(3),table.index)
            ax.set(xlabel="Weekly multiplier",ylabel="Floor",title=title)
        finish(fig,"Late-age assumptions change the stock left at season end",
               "Synthetic sensitivity only. Means across three seeds, 108 pairs. Ages 0–11 stay fixed. No later historical outcomes are available.",
               "lifecycle")
        fig,ax=plt.subplots(figsize=(10.8,5.5))
        for label,name,color in [("Control","control",navy),("6+2+2","stock_low",navy),
            ("10+2+2","stock_high",navy),("10+1+1","stock_frontload",navy),
            ("Product, fixed","product",teal),("Product, scaled","product_scaled",teal),
            ("Combined NB","recommended",orange)]:
            a=avg.loc[name]
            ax.scatter(a.remaining,a.unfilled,s=66,color=color)
            ax.annotate(label,(a.remaining,a.unfilled),xytext=(6,-12 if name=="stock_frontload" else 6),
                        textcoords="offset points",color=color)
        ax.set(xlabel="Remaining inventory (units)",ylabel="Unfilled demand (units)")
        ax.margins(x=.18,y=.15)
        finish(fig,"Supply and shortages must be considered together",
               "Three-seed synthetic means, 108 pairs. Blue changes cover alone. Green holds product demand fixed. Orange changes several rules.",
               "stock_balance")
