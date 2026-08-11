//! U2 收尾 spike：验证 Rust 侧能真实编译链接 sherpa-onnx 并跑通说话人分离。
//!
//! 参数与 Python 版 (docs/spike-sherpa/diarize_sherpa.py) 严格对齐，
//! 这样两边输出可以直接比对 —— 若结果一致，说明绑定没有引入行为差异。
//!
//! 用法: rust-diarize-spike <seg_model> <emb_model> <wav> <out.rttm>

use std::time::Instant;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 5 {
        eprintln!("用法: {} <seg_model> <emb_model> <wav> <out.rttm>", args[0]);
        std::process::exit(2);
    }
    let (seg, emb, wav, out) = (&args[1], &args[2], &args[3], &args[4]);

    // 与 Python 版同参：自动聚类 + 阈值 0.5 + on/off 时长门限
    let config = sherpa_rs::diarize::DiarizeConfig {
        num_clusters: Some(-1),
        threshold: Some(0.5),
        min_duration_on: Some(0.3),
        min_duration_off: Some(0.5),
        provider: None,
        debug: false,
    };

    let t_init = Instant::now();
    let mut sd = sherpa_rs::diarize::Diarize::new(seg, emb, config).expect("模型加载失败");
    let init_s = t_init.elapsed().as_secs_f64();

    let (samples, sample_rate) = sherpa_rs::read_audio_file(wav).expect("音频读取失败");
    let audio_s = samples.len() as f64 / sample_rate as f64;

    let t0 = Instant::now();
    let segments = sd.compute(samples, None).expect("分离失败");
    let proc_s = t0.elapsed().as_secs_f64();

    let mut rttm = String::new();
    for s in &segments {
        rttm.push_str(&format!(
            "SPEAKER meeting 1 {:.3} {:.3} <NA> <NA> spk{} <NA> <NA>\n",
            s.start,
            s.end - s.start,
            s.speaker
        ));
    }
    std::fs::write(out, rttm).expect("写 RTTM 失败");

    let mut speakers: Vec<i32> = segments.iter().map(|s| s.speaker).collect();
    speakers.sort_unstable();
    speakers.dedup();

    println!("模型加载   {:.2}s", init_s);
    println!(
        "分离耗时   {:.2}s  (音频 {:.2}s → {:.1}x 实时)",
        proc_s,
        audio_s,
        audio_s / proc_s
    );
    println!("检出说话人 {} 个: {:?}", speakers.len(), speakers);
    println!("段数       {}", segments.len());
    println!("→ {}", out);
}
