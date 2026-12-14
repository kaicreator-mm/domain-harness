// Vocabulary-only native tokenizer; no context, weights, decode, or CUDA device allocation.
#include "llama.h"
#include "ggml-backend.h"
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <vector>
#include <string>
static void req(bool b,const char*m){if(!b)throw std::runtime_error(m);}
static std::string read(const std::string&p){std::ifstream f(p,std::ios::binary);req(bool(f),"READ");return {std::istreambuf_iterator<char>(f),{}};}
int main(int argc,char**argv){try{
 req(argc==4,"ARGS model template-output manifest");
 llama_backend_init();ggml_backend_load_all();
 auto mp=llama_model_default_params();mp.vocab_only=true;mp.n_gpu_layers=0;
 auto*m=llama_model_load_from_file(argv[1],mp);req(m,"VOCAB_MODEL");const auto*v=llama_model_get_vocab(m);req(llama_vocab_n_tokens(v)==262144,"VOCAB_SIZE");
 const auto*t=llama_model_chat_template(m,nullptr);req(t,"CHAT_TEMPLATE");std::ofstream tf(argv[2],std::ios::binary);tf<<t;tf.close();
 std::ifstream list(argv[3]);req(bool(list),"MANIFEST");std::string id,p;
 while(std::getline(list,id)){req(bool(std::getline(list,p)),"PAIR");auto s=read(p);
 std::vector<llama_token> a(8192),b(8192);int n=llama_tokenize(v,s.data(),s.size(),a.data(),a.size(),true,true),k=llama_tokenize(v,s.data(),s.size(),b.data(),b.size(),false,true);
 req(n>0&&k>0&&n==k+1&&a[0]==2,"BOS");for(int i=0;i<k;i++)req(a[i+1]==b[i],"BOS_PARITY");
 std::cout<<id;for(int i=0;i<n;i++)std::cout<<'\t'<<a[i];std::cout<<'\n';
 }
 llama_model_free(m);llama_backend_free();return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
