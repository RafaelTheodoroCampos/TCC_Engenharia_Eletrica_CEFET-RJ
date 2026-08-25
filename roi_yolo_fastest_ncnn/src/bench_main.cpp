#include "YoloDet.h"
#include <fstream>
#include <sstream>
#include <iomanip>
#include <chrono>

std::vector<std::string> loadNames(const std::string& path) {
    std::vector<std::string> names;
    std::ifstream f(path);
    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty()) names.push_back(line);
    }
    return names;
}

int main(int argc, char** argv) {
    if (argc < 5) {
        printf("uso: %s <param> <bin> <names> <imagem> [n_iters]\n", argv[0]);
        return 1;
    }
    const char* paramPath = argv[1];
    const char* binPath = argv[2];
    std::string namesPath = argv[3];
    std::string imgPath = argv[4];
    int iters = argc > 5 ? atoi(argv[5]) : 20;

    std::vector<std::string> names = loadNames(namesPath);

    cv::Mat srcImg = cv::imread(imgPath);
    if (srcImg.empty()) {
        printf("ERRO: nao consegui abrir a imagem %s\n", imgPath.c_str());
        return 1;
    }
    printf("Imagem: %dx%d\n", srcImg.cols, srcImg.rows);

    YoloDet api;
    api.init(paramPath, binPath);

    std::vector<TargetBox> output;

    // warm-up
    api.detect(srcImg, output);

    double totalMs = 0.0;
    double minMs = 1e9, maxMs = 0.0;
    for (int i = 0; i < iters; i++) {
        auto t0 = std::chrono::high_resolution_clock::now();
        api.detect(srcImg, output);
        auto t1 = std::chrono::high_resolution_clock::now();
        double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        totalMs += ms;
        if (ms < minMs) minMs = ms;
        if (ms > maxMs) maxMs = ms;
    }
    double avgMs = totalMs / iters;

    printf("\n=== RESULTADO BENCHMARK (%d iteracoes) ===\n", iters);
    printf("Media: %.2f ms (%.2f FPS)\n", avgMs, 1000.0 / avgMs);
    printf("Min:   %.2f ms\n", minMs);
    printf("Max:   %.2f ms\n", maxMs);

    printf("\n=== DETECCOES (ultima rodada, %d caixas) ===\n", (int)output.size());
    for (size_t i = 0; i < output.size(); i++) {
        std::string label = (output[i].cate >= 0 && output[i].cate < (int)names.size())
                                 ? names[output[i].cate] : "desconhecido";
        printf("  [%zu] classe=%s score=%.3f bbox=(%d,%d)-(%d,%d)\n",
               i, label.c_str(), output[i].score,
               output[i].x1, output[i].y1, output[i].x2, output[i].y2);

        cv::rectangle(srcImg, cv::Point(output[i].x1, output[i].y1),
                      cv::Point(output[i].x2, output[i].y2), cv::Scalar(0, 255, 0), 2);
        std::ostringstream oss;
        oss << label << " " << std::fixed << std::setprecision(2) << output[i].score;
        cv::putText(srcImg, oss.str(), cv::Point(output[i].x1, std::max(0, output[i].y1 - 8)),
                    cv::FONT_HERSHEY_SIMPLEX, 0.5, cv::Scalar(0, 0, 255), 1);
    }

    cv::imwrite("result.jpg", srcImg);
    printf("\nImagem com deteccoes salva em result.jpg\n");
    return 0;
}
